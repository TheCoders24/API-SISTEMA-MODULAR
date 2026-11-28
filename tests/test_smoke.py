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
        "/admin/logs/",
        "/api-keys/stats",
        "/monitoring/connection-stats",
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


def test_metrics_prometheus(client: TestClient):
    response = client.get("/metrics")
    assert response.status_code == 200
    assert "api_requests_total" in response.text


def test_rutas_protegidas_requieren_jwt(client: TestClient):
    for url in ("/productos/", "/categorias/", "/ventas/listar_ventas"):
        assert client.get(url).status_code == 401
