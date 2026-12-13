"""Pruebas de humo de los endpoints principales."""

import pytest
from fastapi.testclient import TestClient


@pytest.mark.parametrize(
    "url",
    [
        "/health",
        "/health/live",
        "/health/ready",
        "/api/v1/productos/",
        "/api/v1/categorias/",
        "/api/v1/proveedores/",
        "/api/v1/ventas/listar_ventas",
        "/api/v1/metricas/dashboard",
        "/api/v1/api-keys/stats",
    ],
)
def test_endpoint_publico_o_autenticado(client: TestClient, auth_headers, url):
    response = client.get(url, headers=auth_headers)
    assert response.status_code == 200, f"{url}: {response.text}"


def test_health_reporta_sql_server(client: TestClient):
    data = client.get("/health").json()
    assert data["status"] == "healthy"
    assert data["database"]["status"] == "up"


def test_endpoints_admin(client: TestClient, admin_headers):
    for url in ("/api/v1/admin/logs/", "/api/v1/monitoring/connection-stats"):
        respuesta = client.get(url, headers=admin_headers)
        assert respuesta.status_code == 200, f"{url}: {respuesta.text}"


def test_admin_requerido(client: TestClient, auth_headers):
    assert client.get("/api/v1/admin/logs/", headers=auth_headers).status_code == 403
    assert (
        client.get(
            "/api/v1/monitoring/connection-stats", headers=auth_headers
        ).status_code
        == 403
    )


def test_metrics_prometheus(client: TestClient):
    response = client.get("/metrics")
    assert response.status_code == 200
    assert "api_requests_total" in response.text


def test_rutas_protegidas_requieren_jwt(client: TestClient):
    for url in (
        "/api/v1/productos/",
        "/api/v1/categorias/",
        "/api/v1/ventas/listar_ventas",
    ):
        assert client.get(url).status_code == 401
