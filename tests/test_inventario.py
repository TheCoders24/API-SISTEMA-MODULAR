"""Pruebas de movimientos de inventario y pedidos a proveedores."""

from fastapi.testclient import TestClient

from conftest import conexion_pyodbc


def _stock(producto_id: int = 1) -> int:
    with conexion_pyodbc() as conn:
        fila = conn.execute(
            "SELECT stock FROM dbo.productos WHERE id = ?", producto_id
        ).fetchone()
        return int(fila[0])


def _proveedor_id() -> int:
    with conexion_pyodbc() as conn:
        fila = conn.execute(
            "SELECT TOP 1 id FROM dbo.proveedores ORDER BY id"
        ).fetchone()
        assert fila is not None, "No hay proveedores sembrados en la BD de pruebas"
        return int(fila[0])


def test_movimiento_entrada_y_salida(client: TestClient, auth_headers):
    inicial = _stock()
    entrada = client.post(
        "/api/v1/inventario/movimientos",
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
        "/api/v1/inventario/movimientos",
        json={"producto_id": 1, "tipo": "salida", "cantidad": 3, "motivo": "Prueba"},
        headers=auth_headers,
    )
    assert salida.status_code == 201, salida.text
    assert _stock() == inicial


def test_movimiento_sin_stock(client: TestClient, auth_headers):
    respuesta = client.post(
        "/api/v1/inventario/movimientos",
        json={"producto_id": 1, "tipo": "salida", "cantidad": 999999},
        headers=auth_headers,
    )
    assert respuesta.status_code == 400


def test_pedido_y_recepcion(client: TestClient, auth_headers):
    inicial = _stock()
    pedido = client.post(
        "/api/v1/inventario/pedidos",
        json={
            "proveedor_id": _proveedor_id(),
            "detalles": [{"producto_id": 1, "cantidad": 2, "precio": 100.0}],
        },
        headers=auth_headers,
    )
    assert pedido.status_code == 201, pedido.text
    pedido_id = pedido.json()["pedido_id"]

    recepcion = client.post(
        f"/api/v1/inventario/pedidos/{pedido_id}/recepcionar", headers=auth_headers
    )
    assert recepcion.status_code == 200, recepcion.text
    assert _stock() == inicial + 2

    # Restaurar stock para no afectar otros tests.
    restaurar = client.post(
        "/api/v1/inventario/movimientos",
        json={"producto_id": 1, "tipo": "salida", "cantidad": 2, "motivo": "Limpeza test"},
        headers=auth_headers,
    )
    assert restaurar.status_code == 201
    assert _stock() == inicial


def test_clientes(client: TestClient, auth_headers):
    creado = client.post(
        "/api/v1/inventario/clientes",
        json={"nombre": "Cliente Prueba", "email": "cliente@pytest-example.com"},
        headers=auth_headers,
    )
    assert creado.status_code == 201, creado.text
    listado = client.get("/api/v1/inventario/clientes", headers=auth_headers)
    assert listado.status_code == 200
    assert any(c["nombre"] == "Cliente Prueba" for c in listado.json())


def test_anular_venta_repone_stock(client: TestClient, auth_headers):
    inicial = _stock()
    creada = client.post(
        "/api/v1/ventas/",
        json={"detalles": [{"producto_id": 1, "cantidad": 1}]},
        headers=auth_headers,
    )
    assert creada.status_code == 201, creada.text
    assert _stock() == inicial - 1

    anulada = client.post(
        f"/api/v1/ventas/{creada.json()['venta_id']}/anular", headers=auth_headers
    )
    assert anulada.status_code == 200, anulada.text
    assert _stock() == inicial


def test_devolucion_repone_stock(client: TestClient, auth_headers):
    inicial = _stock()
    creada = client.post(
        "/api/v1/ventas/",
        json={"detalles": [{"producto_id": 1, "cantidad": 1}]},
        headers=auth_headers,
    )
    assert creada.status_code == 201
    venta_id = creada.json()["venta_id"]

    devolucion = client.post(
        "/api/v1/inventario/devoluciones",
        json={
            "venta_id": venta_id,
            "detalles": [{"producto_id": 1, "cantidad": 1, "precio": 100}],
            "motivo": "Prueba de devolución",
        },
        headers=auth_headers,
    )
    assert devolucion.status_code == 201, devolucion.text
    assert _stock() == inicial

    listado = client.get("/api/v1/inventario/devoluciones", headers=auth_headers)
    assert listado.status_code == 200


def test_auditoria_y_export_csv(client: TestClient, admin_headers, auth_headers):
    auditoria = client.get("/api/v1/admin/logs/auditoria", headers=admin_headers)
    assert auditoria.status_code == 200, auditoria.text

    csv_resp = client.get("/api/v1/reportes/ventas/export", headers=auth_headers)
    assert csv_resp.status_code == 200, csv_resp.text[:200]
    assert "id,fecha,total" in csv_resp.text

    pdf = client.get("/api/v1/reportes/ventas/pdf", headers=auth_headers)
    assert pdf.status_code == 200
    assert pdf.content.startswith(b"%PDF")

    almacenes = client.get("/api/v1/inventario/almacenes", headers=auth_headers)
    assert almacenes.status_code == 200
    assert any(a["nombre"] == "Principal" for a in almacenes.json())


def test_listados_inventario(client: TestClient, auth_headers):
    for url in ("/api/v1/inventario/movimientos", "/api/v1/inventario/pedidos", "/api/v1/inventario/stock-bajo"):
        respuesta = client.get(url, headers=auth_headers)
        assert respuesta.status_code == 200, f"{url}: {respuesta.text}"
