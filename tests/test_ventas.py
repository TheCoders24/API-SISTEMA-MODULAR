"""Pruebas de la transacción de ventas y stock."""

from conftest import conexion_pyodbc
from fastapi.testclient import TestClient


def _stock(producto_id: int = 1) -> int:
    with conexion_pyodbc() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT stock FROM dbo.productos WHERE id = ?", producto_id
        )
        fila = cursor.fetchone()
        return int(fila[0]) if fila else 0


def test_crear_y_eliminar_venta_restaura_stock(client: TestClient, auth_headers):
    stock_inicial = _stock()

    response = client.post(
        "/api/v1/ventas/",
        json={"detalles": [{"producto_id": 1, "cantidad": 1}], "usuario_id": None},
        headers=auth_headers,
    )
    assert response.status_code == 201, response.text
    venta_id = response.json()["venta_id"]

    assert _stock() == stock_inicial - 1

    eliminar = client.delete(f"/api/v1/ventas/{venta_id}", headers=auth_headers)
    assert eliminar.status_code == 200, eliminar.text
    assert _stock() == stock_inicial


def test_venta_con_stock_insuficiente(client: TestClient, auth_headers):
    response = client.post(
        "/api/v1/ventas/",
        json={"detalles": [{"producto_id": 1, "cantidad": 999999}]},
        headers=auth_headers,
    )
    assert response.status_code == 422


def test_ventas_concurrentes_no_dejan_stock_negativo(client: TestClient, auth_headers):
    from concurrent.futures import ThreadPoolExecutor

    stock_inicial = _stock()
    assert stock_inicial >= 2
    payload = {"detalles": [{"producto_id": 1, "cantidad": 1}], "usuario_id": None}

    def crear(_: int):
        return client.post("/api/v1/ventas/", json=payload, headers=auth_headers)

    with ThreadPoolExecutor(max_workers=2) as pool:
        respuestas = list(pool.map(crear, range(2)))

    creadas = [r for r in respuestas if r.status_code == 201]
    assert _stock() >= 0
    assert _stock() == stock_inicial - len(creadas)

    for r in creadas:
        eliminar = client.delete(
            f"/api/v1/ventas/{r.json()['venta_id']}", headers=auth_headers
        )
        assert eliminar.status_code == 200, eliminar.text
    assert _stock() == stock_inicial
