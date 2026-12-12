"""Autenticación WebSocket con JWT (python-jose) y sesiones en SQL Server.

Soporta autenticación por:
1. Query parameter ``?token=...`` (método legado, menos seguro)
2. Subprotocolo WebSocket ``Sec-WebSocket-Protocol: bearer.<token>`` (recomendado)
"""

import logging
from datetime import datetime, timedelta, timezone
from typing import Optional, Tuple

from fastapi import WebSocket, status
from jose import JWTError, jwt

from ....Login.auth import (
    ALGORITHM,
    JWT_AUDIENCE,
    JWT_ISSUER,
    get_verification_key,
    get_token_expiration_minutes,
    validate_token_payload,
)
from ...presentation.websocket.error_messages import ErrorMessageManager, ErrorType
from ..database.sqlserver_manager import sqlserver_manager

logger = logging.getLogger(__name__)


def utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class WebSocketAuthenticator:
    async def decode_token(self, token: str) -> dict:
        """Valida firma, emisor, audiencia y estructura del token de Login."""
        payload = jwt.decode(
            token,
            get_verification_key(),
            algorithms=[ALGORITHM],
            audience=JWT_AUDIENCE,
            issuer=JWT_ISSUER,
        )
        return await validate_token_payload(payload)

    async def extract_token_from_websocket(
        self, websocket: WebSocket
    ) -> Optional[str]:
        """Extrae el token JWT de las cabeceras del WebSocket.

        Prioridad:
        1. Subprotocolo ``Sec-WebSocket-Protocol: bearer.<token>`` (más seguro)
        2. Query parameter ``?token=...`` (método legacy)
        """
        # 1. Intentar subprotocolo WebSocket (más seguro)
        sec_ws_protocol = websocket.headers.get("sec-websocket-protocol")
        if sec_ws_protocol:
            # Formato: "bearer.<token>" o "bearer <token>"
            for protocol in sec_ws_protocol.split(","):
                protocol = protocol.strip()
                if protocol.startswith("bearer.") or protocol.startswith("bearer "):
                    token_candidate = protocol[len("bearer."):].strip() if protocol.startswith("bearer.") else protocol[len("bearer "):].strip()
                    if token_candidate:
                        return token_candidate

        # 2. Query parameter (legacy, menos seguro)
        token = websocket.query_params.get("token")
        if token:
            return token

        # 3. Cookie HttpOnly (mismo origen via BFF/proxy)
        cookie_token = websocket.cookies.get("token")
        return cookie_token

    async def authenticate_websocket(
        self, websocket: WebSocket, token: Optional[str] = None
    ) -> Tuple[bool, Optional[dict]]:
        """Autentica el WebSocket y comprueba la sesión activa en SQL Server."""
        # Extraer token si no se pasó directamente
        if token is None:
            token = await self.extract_token_from_websocket(websocket)

        if not token:
            await self._close_with_error(
                websocket, ErrorType.AUTHENTICATION_FAILED, "Token requerido"
            )
            return False, None

        try:
            payload = await self.decode_token(token)
            if payload.get("type") == "refresh":
                await self._close_with_error(
                    websocket, ErrorType.AUTHENTICATION_FAILED, "Refresh token inválido"
                )
                return False, None

            async with sqlserver_manager.get_connection() as conn:
                revocado = await conn.fetchrow(
                    """
                    SELECT TOP (1) 1 AS existe
                    FROM dbo.token_revocations WHERE jti = :jti
                    """,
                    {"jti": payload.get("jti")},
                )
            if revocado:
                await self._close_with_error(
                    websocket, ErrorType.SESSION_EXPIRED, "Token revocado"
                )
                return False, None

            user_id = str(payload.get("sub"))

            async with sqlserver_manager.get_connection() as conn:
                session = await conn.fetchrow(
                    """
                    SELECT TOP (1) session_id, expires_at, is_active
                    FROM dbo.user_sessions
                    WHERE user_id = :user_id
                    ORDER BY last_activity DESC
                    """,
                    {"user_id": user_id},
                )

            if session and (
                not session.get("is_active")
                or (session.get("expires_at") and session["expires_at"] <= utc_now())
            ):
                await self._close_with_error(
                    websocket, ErrorType.SESSION_EXPIRED, "Sesión expirada"
                )
                return False, None

            return True, payload

        except JWTError as e:
            logger.warning("JWT de WebSocket inválido: %s", e)
            await self._close_with_error(
                websocket, ErrorType.AUTHENTICATION_FAILED, "Token inválido"
            )
            return False, None
        except Exception as e:
            logger.exception("Error autenticando WebSocket")
            await self._close_with_error(
                websocket, ErrorType.INTERNAL_ERROR, str(e)
            )
            return False, None

    async def _close_with_error(
        self,
        websocket: WebSocket,
        error_type: str,
        details: str,
    ):
        """Cierra el WebSocket enviando un mensaje de error estructurado."""
        try:
            error_value = error_type.value if hasattr(error_type, "value") else str(error_type)
            await websocket.send_json({
                "type": "error",
                "status": "error",
                "error": error_value,
                "message": details,
                "timestamp": utc_now().isoformat(),
            })
        except Exception:
            pass
        try:
            await websocket.close(code=4003, reason=details)
        except Exception:
            pass


# Instancia global
websocket_auth = WebSocketAuthenticator()


async def get_websocket_auth() -> WebSocketAuthenticator:
    """Dependency para obtener el autenticador de WebSocket."""
    return websocket_auth
