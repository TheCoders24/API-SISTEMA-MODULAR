"""Alias de compatibilidad: la implementación vive en ``infrastructure.security``."""

from ..security.websocket_auth import WebSocketAuthenticator, websocket_auth

__all__ = ["WebSocketAuthenticator", "websocket_auth"]
