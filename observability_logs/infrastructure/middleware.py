"""Middleware global de trazabilidad: un único log por petición."""

import os
import time
from typing import Optional

from fastapi import Request
from jose import jwt
from starlette.middleware.base import BaseHTTPMiddleware

from ..application.context import LogContext
from ..application.factory import LogFactory
from ..domain.enums import LogCategory, LogLevel
from ..domain.value_objects import generate_trace_id

# Constantes de autenticación: se reutilizan las de Login.auth para no
# duplicarsecretos ni configuración (firma verificada con jose.jwt).
try:  # observability_logs importado como subpaquete del proyecto
    from ...Login.auth import ALGORITHM, JWT_AUDIENCE, JWT_ISSUER, get_secret_key
except Exception:  # pragma: no cover - rutas alternativas de importación
    try:
        from Login.auth import ALGORITHM, JWT_AUDIENCE, JWT_ISSUER, get_secret_key
    except Exception:
        # Último recurso: misma configuración que Login.auth, leída del entorno.
        def get_secret_key() -> str:
            if os.getenv("ENV", "development").lower() == "development":
                return os.getenv("DEV_SECRET", "dev-secret-only-local")
            secret = os.getenv("SECRET_KEY")
            if not secret:
                raise RuntimeError("SECRET_KEY no configurada en producción")
            return secret

        ALGORITHM = os.getenv("ALGORITHM", "HS256")
        JWT_ISSUER = os.getenv("JWT_ISSUER", "inventory-api")
        JWT_AUDIENCE = os.getenv("JWT_AUDIENCE", "inventory-client")


class ObservabilityMiddleware(BaseHTTPMiddleware):
    """Inyecta trace_id, escribe un log final y añade X-Trace-ID."""

    def __init__(
        self,
        app,
        log_service,
        ws_publisher=None,
        exclude_paths: Optional[list] = None,
    ):
        super().__init__(app)
        self.log_service = log_service
        self.ws_publisher = ws_publisher
        self.exclude_paths = exclude_paths or [
            "/health",
            "/metrics",
            "/docs",
            "/redoc",
            "/openapi.json",
        ]

    async def dispatch(self, request: Request, call_next):
        if any(request.url.path.startswith(path) for path in self.exclude_paths):
            return await call_next(request)

        trace_id = self._get_trace_id(request)
        context = LogContext(request=request)
        context.trace_id = trace_id

        user_info = self._get_user_info(request)
        if user_info:
            context.user_id = user_info.get("user_id")
            context.role = user_info.get("role")

        request.state.log_context = context
        request.state.trace_id = trace_id

        start_time = time.perf_counter()

        try:
            response = await call_next(request)
            duration_ms = round((time.perf_counter() - start_time) * 1000, 2)

            end_log = LogFactory.create(
                level=LogLevel.INFO,
                category=LogCategory.SYSTEM,
                action="REQUEST_END",
                message=f"{request.method} {request.url.path} -> {response.status_code}",
                context=context,
                metadata={
                    "method": request.method,
                    "path": request.url.path,
                    "status_code": response.status_code,
                    "duration_ms": duration_ms,
                },
            )
            await self._safe_write(end_log)
            await self._safe_publish(end_log)

            response.headers["X-Trace-ID"] = trace_id
            return response

        except Exception as exc:
            duration_ms = round((time.perf_counter() - start_time) * 1000, 2)

            error_log = LogFactory.create(
                level=LogLevel.ERROR,
                category=LogCategory.SYSTEM,
                action="REQUEST_ERROR",
                message=f"{request.method} {request.url.path}: {exc}",
                context=context,
                metadata={
                    "method": request.method,
                    "path": request.url.path,
                    "error_type": type(exc).__name__,
                    "error_message": str(exc),
                    "duration_ms": duration_ms,
                },
            )
            await self._safe_write(error_log)
            await self._safe_publish(error_log)
            raise

    async def _safe_write(self, log) -> None:
        """Escritura asíncrona: un fallo de auditoría no rompe la petición."""
        try:
            await self.log_service.write(log)
        except Exception:
            pass

    async def _safe_publish(self, log) -> None:
        if not self.ws_publisher:
            return
        try:
            await self.ws_publisher.publish(log)
        except Exception:
            pass

    def _get_trace_id(self, request: Request) -> str:
        trace_id = request.headers.get("X-Trace-ID")
        if not trace_id:
            trace_id = request.headers.get("X-Request-ID")
        return trace_id or generate_trace_id()

    def _get_user_info(self, request: Request) -> Optional[dict]:
        """Decodifica el JWT verificando firma, audiencia y emisor."""
        payload = None
        try:
            auth_header = request.headers.get("Authorization")
            if auth_header and auth_header.startswith("Bearer "):
                token = auth_header.split(" ", 1)[1].strip()
                if token:
                    payload = jwt.decode(
                        token,
                        get_secret_key(),
                        algorithms=[ALGORITHM],
                        audience=JWT_AUDIENCE,
                        issuer=JWT_ISSUER,
                    )
        except Exception:
            payload = None

        if not payload:
            return None

        user_id = payload.get("sub") or payload.get("id")
        role = payload.get("role") or payload.get("rol")
        if isinstance(role, (list, tuple, set)):
            role = ", ".join(str(item) for item in role)

        return {
            "user_id": str(user_id) if user_id is not None else None,
            "role": str(role) if role is not None else None,
        }
