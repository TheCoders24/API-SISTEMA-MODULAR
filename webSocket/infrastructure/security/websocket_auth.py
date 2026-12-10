"""Autenticación WebSocket con JWT (python-jose) y sesiones en SQL Server."""

import logging
from datetime import datetime, timedelta, timezone
from typing import Optional, Tuple

from fastapi import HTTPException, WebSocket, status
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

    async def authenticate_websocket(
        self, websocket: WebSocket, token: Optional[str] = None
    ) -> Tuple[bool, Optional[dict]]:
        """Autentica el WebSocket y comprueba la sesión activa en SQL Server."""
        if not token:
            await self._close_with_error(
                websocket, ErrorType.AUTHENTICATION_FAILED, "Token requerido"
            )
            return False, None

        try:
            payload = await self.decode_token(token)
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

            # El login puede emitir JWT sin crear fila en user_sessions; en ese
            # caso basta la validación del token. Si hay sesión, debe estar activa.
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
        except HTTPException:
            await self._close_with_error(
                websocket, ErrorType.AUTHENTICATION_FAILED, "Token inválido"
            )
            return False, None
        except Exception as e:
            logger.exception("Error autenticando WebSocket")
            await self._close_with_error(websocket, ErrorType.INTERNAL_ERROR, str(e))
            return False, None

    async def create_user_session(
        self,
        user_id: str,
        username: str,
        email: str,
        role: str,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> str:
        """Crea o renueva la sesión del usuario en SQL Server."""
        now = utc_now()
        session_id = f"session_{user_id}_{now.timestamp()}"
        expires_at = now + timedelta(minutes=get_token_expiration_minutes())

        values = {
            "session_id": session_id,
            "user_id": user_id,
            "username": username,
            "email": email,
            "role": role,
            "now": now,
            "ip_address": ip_address,
            "user_agent": user_agent,
            "expires_at": expires_at,
        }

        async with sqlserver_manager.get_connection() as conn:
            updated = await conn.execute(
                """
                UPDATE dbo.user_sessions
                SET last_activity = :now,
                    expires_at = :expires_at,
                    is_active = 1
                WHERE session_id = :session_id
                """,
                values,
            )
            if not updated:
                await conn.execute(
                    """
                    INSERT INTO dbo.user_sessions
                        (session_id, user_id, username, email, role, login_time,
                         last_activity, ip_address, user_agent, is_active,
                         expires_at, created_at)
                    VALUES
                        (:session_id, :user_id, :username, :email, :role, :now,
                         :now, :ip_address, :user_agent, 1, :expires_at, SYSDATETIME())
                    """,
                    values,
                )

        return session_id

    async def update_session_activity(self, user_id: str) -> None:
        """Actualiza ``last_activity`` de las sesiones activas del usuario."""
        async with sqlserver_manager.get_connection() as conn:
            await conn.execute(
                """
                UPDATE dbo.user_sessions
                SET last_activity = SYSDATETIME()
                WHERE user_id = :user_id AND is_active = 1
                """,
                {"user_id": user_id},
            )

    async def _close_with_error(
        self,
        websocket: WebSocket,
        error_type: ErrorType,
        details: Optional[str] = None,
    ) -> None:
        """Cierra el socket enviando un error estructurado."""
        error_msg = ErrorMessageManager.get_error_message(error_type, details)
        try:
            await websocket.send_json({"error": error_msg, "status": "error"})
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        except Exception as e:
            logger.debug("No se pudo enviar el error WebSocket: %s", e)


websocket_auth = WebSocketAuthenticator()
