"""Pruebas de movimientos de inventario y pedidos a proveedores."""

from fastapi.testclient import TestClient

from conftest import conexion_pyodbc


def _stock(producto_id: int = 1) -> int:
    with conexion_pyodbc() as conn:
        fila = conn.execute(
            "SELECT stock FROM dbo.productos WHERE id = ?", producto_id
        ).fetchone()
        return int(fila[0])


def test_movimiento_entrada_y_salida(client: TestClient, auth_headers):
    inicial = _stock()
    entrada = client.post(
        "/inventario/movimientos",
        json={
            "producto_id": 1,
            "tipo": "entrada",
            "cantidad": 3,
            "motivo": "Prueba",
        },
        headers=auth_headers,
    )
    assert entrada.status_code == 201, entrada.text
    assert _stock() == inicial + 3

    salida = client.post(
        "/inventario/movimientos",
        json={"producto_id": 1, "tipo": "salida", "cantidad": 3, "motivo": "Prueba"},
        headers=auth_headers,
    )
    assert salida.status_code == 201, salida.text
    assert _stock() == inicial


def test_movimiento_sin_stock(client: TestClient, auth_headers):
    respuesta = client.post(
        "/inventario/movimientos",
        json={"producto_id": 1, "tipo": "salida", "cantidad": 999999},
        headers=auth_headers,
    )
    assert respuesta.status_code == 400


def test_pedido_y_recepcion(client: TestClient, auth_headers):
    inicial = _stock()
    pedido = client.post(
        "/inventario/pedidos",
        json={
            "proveedor_id": 1,
            "detalles": [{"producto_id": 1, "cantidad": 2, "precio": 100.0}],
        },
        headers=auth_headers,
    )
    assert pedido.status_code == 201, pedido.text
    pedido_id = pedido.json()["pedido_id"]

    recepcion = client.post(
        f"/inventario/pedidos/{pedido_id}/recepcionar", headers=auth_headers
    )
    assert recepcion.status_code == 200, recepcion.text
    assert _stock() == inicial + 2

    # Restaurar stock para no afectar otros tests.
    restaurar = client.post(
        "/inventario/movimientos",
        json={"producto_id": 1, "tipo": "salida", "cantidad": 2, "motivo": "Limpeza test"},
        headers=auth_headers,
    )
    assert restaurar.status_code == 201
    assert _stock() == inicial


def test_listados_inventario(client: TestClient, auth_headers):
    for url in ("/inventario/movimientos", "/inventario/pedidos", "/inventario/stock-bajo"):
        respuesta = client.get(url, headers=auth_headers)
        assert respuesta.status_code == 200, f"{url}: {respuesta.text}"
