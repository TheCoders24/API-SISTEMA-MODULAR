"""Pruebas de los endpoints de monitoreo sobre DMVs de SQL Server."""

from fastapi.testclient import TestClient


def test_detalles_de_conexiones(client: TestClient, admin_headers):
    response = client.get("/api/v1/monitoring/connection-details", headers=admin_headers)
    assert response.status_code == 200, response.text
    assert "connections" in response.json()


def test_rendimiento(client: TestClient, admin_headers):
    response = client.get("/api/v1/monitoring/db-performance", headers=admin_headers)
    assert response.status_code == 200, response.text
    assert "table_stats" in response.json()


def test_usuarios_activos(client: TestClient, admin_headers):
    response = client.get("/api/v1/monitoring/active-users", headers=admin_headers)
    assert response.status_code == 200, response.text
    assert "total_active" in response.json()
