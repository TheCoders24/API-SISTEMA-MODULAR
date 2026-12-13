"""Regresión del contrato canónico ``/api/v1``.

Verifica que las rutas antiguas (raíz) ya no existen y que las canónicas
están montadas. Complementa la suite funcional existente.
"""

import pytest
from fastapi.testclient import TestClient

LEGACY_PATHS = (
    "/auth/login",
    "/productos/",
    "/ventas/",
    "/inventario/clientes",
    "/admin/logs/",
    "/monitoring/active-users",
    "/seguridad/blocked-ips",
    "/v2/test/hello",
)


@pytest.mark.parametrize("path", LEGACY_PATHS)
def test_rutas_legadas_eliminadas(client: TestClient, path):
    assert client.get(path).status_code == 404


def test_login_canonico_existe(client: TestClient):
    # 422 = la ruta existe y falta el cuerpo; 404 significaría que no se montó.
    assert client.post("/api/v1/auth/login", json={}).status_code == 422


def test_protegidas_canonicas_existen(client: TestClient):
    assert client.get("/api/v1/productos/").status_code == 401
    assert client.get("/api/v1/seguridad/blocked-ips").status_code in (401, 403)


def test_openapi_sin_duplicados_ni_raiz(client: TestClient):
    paths = set(client.get("/openapi.json").json()["paths"])

    assert "/api/v1/auth/login" in paths
    assert not any(
        path == "/auth/login"
        or path.startswith(("/productos", "/ventas", "/inventario"))
        for path in paths
    )
