"""Pruebas de los endpoints reales de observabilidad sobre SQL Server."""

from fastapi.testclient import TestClient


def test_listado_de_logs_con_filtros(client: TestClient, auth_headers):
    client.get("/health")  # generar tráfico (health está excluido de logs)
    client.get("/productos/", headers=auth_headers)

    response = client.get(
        "/admin/logs/",
        params={"limit": 10, "category": "SYSTEM"},
        headers=auth_headers,
    )
    assert response.status_code == 200, response.text
    datos = response.json()["data"]
    assert datos["total"] >= 1
    assert isinstance(datos["logs"], list)


def test_stats_y_alertas(client: TestClient, auth_headers):
    stats = client.get(
        "/admin/logs/stats", params={"period": "24h", "group_by": "category"},
        headers=auth_headers,
    )
    assert stats.status_code == 200, stats.text

    alertas = client.get("/admin/logs/alerts", headers=auth_headers)
    assert alertas.status_code == 200, alertas.text
