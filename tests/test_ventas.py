"""Pruebas de la transacción de ventas y stock."""

from fastapi.testclient import TestClient

from conftest import conexion_pyodbc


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
