"""Middleware de seguridad: bloquea IPs y registra intentos sospechosos."""

import re

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from ...core.config import settings
from ..application.services import LogService, is_suspicious

CAMPOS_SENSIBLES = ("password", "refresh_token", "access_token", "X-API-KEY", "Authorization")


def _redactar(payload: str) -> str:
    for campo in CAMPOS_SENSIBLES:
        payload = re.sub(
            rf'("{re.escape(campo)}"\s*:\s*)"[^"]*"',
            r'\1"***REDACTED***"',
            payload,
            flags=re.IGNORECASE,
        )
    return payload[:2000]


class LogSecurityMiddleware(BaseHTTPMiddleware):
    def __init__(self, app):
        super().__init__(app)
        self.log_service = LogService()

    async def dispatch(self, request: Request, call_next):
        if not settings.SECURITY_BLOCK_ENABLED:
            return await call_next(request)

        ip = request.client.host if request.client else "unknown"
        ruta = str(request.url.path)
        excluidas = tuple(settings.SECURITY_EXCLUDED_PATHS or [])
        excluida: bool = any(ruta.startswith(p) for p in excluidas)

        # TAREA 6: el rate limiter propio excluye /health, pero este middleware
        # bloqueaba por IP ANTES de mirar la ruta. Los monitoreos deben pasar
        # siempre, incluso si la IP tiene intentos fallidos previos.
        if not excluida and await self.log_service.is_ip_blocked(ip):
            return JSONResponse(
                {"detail": "Demasiados intentos sospechosos"}, status_code=429
            )

        registrar = not excluida
        payload = ""
        if registrar:
            payload = _redactar((await request.body()).decode(errors="ignore"))

        response = await call_next(request)

        # Solo un payload con patrones de ataque reales cuenta como intento
        # sospechoso. Un 401/404/422 normal (sesión vencida, lista vacía,
        # validación) NO debe acumular ni bloquear la IP.
        if registrar and is_suspicious(payload):
            await self.log_service.register_attempt(
                ip, ruta, payload, motivo="SQL Injection / XSS"
            )

        return response
