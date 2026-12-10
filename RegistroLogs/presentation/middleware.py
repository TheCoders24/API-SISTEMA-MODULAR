<<<<<<< HEAD
from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from ..application.services import LogService, is_suspicious

=======
"""Middleware de seguridad: bloquea IPs y registra intentos sospechosos."""

import re

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from ..application.services import LogService, is_suspicious

RUTAS_EXCLUIDAS = ("/auth/", "/api-keys/", "/ws/", "/metrics", "/health")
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


>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
class LogSecurityMiddleware(BaseHTTPMiddleware):
    def __init__(self, app):
        super().__init__(app)
        self.log_service = LogService()

    async def dispatch(self, request: Request, call_next):
<<<<<<< HEAD
        ip = request.client.host
        route = str(request.url.path)
        body_bytes = await request.body()
        payload = body_bytes.decode(errors="ignore")

        # Bloqueo
        if await self.log_service.is_ip_blocked(ip):
            return JSONResponse({"detail":"Demasiados intentos sospechosos"}, status_code=429)

        response = await call_next(request)

        # Registrar si error 4xx o patrón sospechoso
        if response.status_code >= 400 or is_suspicious(payload):
            await self.log_service.register_attempt(ip, route, payload)
=======
        ip = request.client.host if request.client else "unknown"
        ruta = str(request.url.path)
        excluida: bool = any(ruta.startswith(p) for p in RUTAS_EXCLUIDAS)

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

        if registrar and (response.status_code >= 400 or is_suspicious(payload)):
            # Etiqueta correcta: un 404/409/422 NO es un ataque.
            motivo = (
                "SQL Injection / XSS"
                if is_suspicious(payload)
                else f"HTTP_{response.status_code}"
            )
            await self.log_service.register_attempt(ip, ruta, payload, motivo)
>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0

        return response
