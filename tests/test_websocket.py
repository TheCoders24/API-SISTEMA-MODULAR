"""Pruebas del WebSocket con autenticación por token."""

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect


def test_websocket_rechaza_token_invalido(client: TestClient):
    with client.websocket_connect("/api/v1/ws/connect/1/general?token=token-invalido") as ws:
        mensaje = ws.receive_json()
        assert mensaje["status"] == "error"
        assert "error" in mensaje
        with pytest.raises(WebSocketDisconnect):
            ws.receive_json()


def test_websocket_acepta_token_valido(client: TestClient, auth_headers):
    from jose import jwt

    token = auth_headers["Authorization"].split(" ", 1)[1]
    user_id = jwt.get_unverified_claims(token)["sub"]
    with client.websocket_connect(f"/api/v1/ws/connect/{user_id}/general?token={token}") as ws:
        mensaje = ws.receive_json()
        assert mensaje["type"] == "connection_established"
