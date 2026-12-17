"""Pruebas de idempotencia en POST /api/v1/ventas/."""

import uuid

from conftest import conexion_pyodbc
from fastapi.testclient import TestClient


def _stock(producto_id: int = 1) -> int:
    with conexion_pyodbc() as conn:
        fila = conn.execute(
            "SELECT stock FROM dbo.productos WHERE id = ?", producto_id
        ).fetchone()
        return int(fila[0])


def test_post_venta_con_idempotency_key_se_reproduce(client: TestClient, auth_headers):
    stock_inicial = _stock()
    clave = uuid.uuid4().hex
    payload = {"detalles": [{"producto_id": 1, "cantidad": 1}], "usuario_id": None}
    headers = {**auth_headers, "Idempotency-Key": clave}

    primera = client.post("/api/v1/ventas/", json=payload, headers=headers)
    assert primera.status_code == 201, primera.text
    assert _stock() == stock_inicial - 1

    segunda = client.post("/api/v1/ventas/", json=payload, headers=headers)
    assert segunda.status_code == 201, segunda.text
    assert segunda.json() == primera.json()
    assert segunda.headers.get("Idempotency-Replayed") == "true"
    assert _stock() == stock_inicial - 1

    venta_id = primera.json()["venta_id"]
    eliminar = client.delete(f"/api/v1/ventas/{venta_id}", headers=auth_headers)
    assert eliminar.status_code == 200, eliminar.text
    assert _stock() == stock_inicial
