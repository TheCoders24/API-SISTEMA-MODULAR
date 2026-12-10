"""Pruebas de humo de los endpoints principales."""

import pytest
from fastapi.testclient import TestClient


@pytest.mark.parametrize(
    "url",
    [
        "/health",
        "/health/live",
        "/health/ready",
        "/productos/",
        "/v1/productos/",
        "/categorias/",
        "/proveedores/",
        "/ventas/listar_ventas",
        "/metricas/dashboard",
        "/api-keys/stats",
        "/v2/test/hello",
    ],
)
def test_endpoint_publico_o_autenticado(client: TestClient, auth_headers, url):
    response = client.get(url, headers=auth_headers)
    assert response.status_code == 200, f"{url}: {response.text}"


def test_health_reporta_sql_server(client: TestClient):
    data = client.get("/health").json()
    assert data["status"] == "ok"
    assert data["sql_server"] is True


def test_endpoints_admin(client: TestClient, admin_headers):
    for url in ("/admin/logs/", "/monitoring/connection-stats"):
        respuesta = client.get(url, headers=admin_headers)
        assert respuesta.status_code == 200, f"{url}: {respuesta.text}"


def test_admin_requerido(client: TestClient, auth_headers):
    assert client.get("/admin/logs/", headers=auth_headers).status_code == 403
    assert client.get("/monitoring/connection-stats", headers=auth_headers).status_code == 403


def test_metrics_prometheus(client: TestClient):
    response = client.get("/metrics")
    assert response.status_code == 200
    assert "api_requests_total" in response.text


def test_rutas_protegidas_requieren_jwt(client: TestClient):
    for url in ("/productos/", "/categorias/", "/ventas/listar_ventas"):
        assert client.get(url).status_code == 401
