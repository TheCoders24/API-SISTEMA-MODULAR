"""Autenticación reutilizable para handshakes WebSocket (capa presentation).

Por qué existe
-------------
El navegador NO permite enviar cabeceras personalizadas (``Authorization``) en
``new WebSocket()``. Este módulo centraliza las tres fuentes válidas de token y
la verificación del JWT, de modo que ningún endpoint WebSocket tenga que
reimplementarlas ni pueda olvidarse de validar.

Reglas de seguridad
-------------------
1. La identidad SIEMPRE se deriva del claim ``sub`` del JWT verificado.
   Cualquier ``user_id`` recibido por query/path se ignora (anti-suplantación).
2. El ``Origin`` se valida contra una allowlist explícita. CORS no aplica a
   WebSocket: sin este check existe CSWSH (Cross-Site WebSocket Hijacking).
3. Los rechazos usan ``accept()`` + ``close(code)`` para que el navegador vea
   un close code (4401/4403) en lugar de un handshake 403 opaco.
"""

from __future__ import annotations

import logging
from enum import IntEnum
from typing import Any, Optional

from fastapi import WebSocket
from jose import jwt

from ...core.config import settings
from ...Login.auth import (
    ALGORITHM,
    JWT_AUDIENCE,
    JWT_ISSUER,
    get_secret_key,
    validate_token_payload,
)

logger = logging.getLogger(__name__)


class WsCloseCode(IntEnum):
    """Close codes privados (rango 4000-4999) del contrato WebSocket."""

    POLICY_VIOLATION = 1008
    INTERNAL_ERROR = 1011
    UNAUTHORIZED = 4401
    FORBIDDEN = 4403


def allowed_origins() -> set[str]:
    """Allowlist efectiva de ``Origin`` para WebSocket.

    ``CORS_ORIGINS=["*"]`` solo se permite en desarrollo para HTTP; para
    WebSocket seguimos exigiendo orígenes locales conocidos (CSWSH).
    """
    configured = {
        origin.rstrip("/")
        for origin in configured_origins()
        if origin and origin != "*"
    }
    configured.update(
        {
            "http://localhost:3000",
            "http://127.0.0.1:3000",
        }
    )
    return configured


def configured_origins() -> list[str]:
    """Normaliza ``settings.CORS_ORIGINS`` a lista de strings."""
    raw = getattr(settings, "CORS_ORIGINS", [])
    if isinstance(raw, str):
        return [item.strip() for item in raw.split(",") if item.strip()]
    return [str(item).strip() for item in raw if str(item).strip()]


def origin_is_allowed(origin: Optional[str]) -> bool:
    """``None`` = cliente no-navegador (wscat/tests); se permite."""
    if not origin:
        return True
    return origin.rstrip("/") in allowed_origins()


def extract_token(websocket: WebSocket) -> Optional[str]:
    """Extrae el JWT por orden de preferencia.

    1. Subprotocolo ``Sec-WebSocket-Protocol: bearer.<token>``.
    2. Query param ``?token=...`` (compatible con el frontend actual).
    3. Cookie HttpOnly ``token`` (si el WS se sirve tras el mismo origen/BFF).
    """
    protocol_header = websocket.headers.get("sec-websocket-protocol")
    if protocol_header:
        for protocol in protocol_header.split(","):
            value = protocol.strip()
            if value.startswith("bearer."):
                return value[len("bearer.") :].strip() or None
            if value.startswith("bearer "):
                return value[len("bearer ") :].strip() or None

    token = websocket.query_params.get("token")
    if token:
        return token

    return websocket.cookies.get("token")


async def close_rejected(
    websocket: WebSocket,
    code: WsCloseCode,
    reason: str,
    *,
    origin: Optional[str] = None,
    channel: Optional[str] = None,
) -> None:
    """Acepta y cierra para exponer un close code legible al cliente."""
    logger.warning(
        "WS rechazado code=%s reason=%s origin=%s channel=%s",
        int(code),
        reason,
        origin,
        channel,
    )
    try:
        await websocket.accept()
        await websocket.close(code=int(code), reason=reason)
    except Exception:  # pragma: no cover - el cliente pudo irse antes
        logger.debug("No se pudo cerrar el WS rechazado", exc_info=True)


async def websocket_auth(
    websocket: WebSocket,
    *,
    allowed_channels: Optional[frozenset[str]] = None,
    channel: Optional[str] = None,
) -> Optional[dict[str, Any]]:
    """Valida Origin + canal + JWT y devuelve los claims.

    Devuelve ``None`` cuando ya rechazó la conexión (no volver a ``accept()``).
    En éxito NO acepta el socket: el endpoint decide si negociar subprotocolo.
    """
    origin = websocket.headers.get("origin")
    if not origin_is_allowed(origin):
        await close_rejected(
            websocket, WsCloseCode.FORBIDDEN, "Origin no permitido", origin=origin
        )
        return None

    if allowed_channels is not None and channel not in allowed_channels:
        await close_rejected(
            websocket,
            WsCloseCode.FORBIDDEN,
            f"Canal no permitido: {channel}",
            origin=origin,
            channel=channel,
        )
        return None

    token = extract_token(websocket)
    if not token:
        await close_rejected(
            websocket,
            WsCloseCode.UNAUTHORIZED,
            "Token requerido",
            origin=origin,
            channel=channel,
        )
        return None

    try:
        payload = jwt.decode(
            token,
            get_secret_key(),
            algorithms=[ALGORITHM],
            audience=JWT_AUDIENCE,
            issuer=JWT_ISSUER,
        )
        payload = await validate_token_payload(payload)
    except Exception as exc:  # noqa: BLE001 - se traduce a un close code
        logger.warning("JWT WebSocket inválido: %s", exc)
        await close_rejected(
            websocket,
            WsCloseCode.UNAUTHORIZED,
            "Token inválido o expirado",
            origin=origin,
            channel=channel,
        )
        return None

    # Identidad derivada del token. Nunca del query/path del cliente.
    payload["user_id"] = str(payload.get("sub"))
    return payload
