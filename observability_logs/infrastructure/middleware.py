<<<<<<< HEAD
from fastapi import Request
import jwt
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response
from typing import Dict, Optional
import time

# ✅ CORRECCIÓN DE IMPORTS (Añadidos .. para indicar carpetas superiores)
from ..application.context import LogContext
from ..application.factory import LogFactory
from ..domain.enums import LogLevel, LogCategory
from ..domain.value_objects import generate_trace_id


class ObservabilityMiddleware(BaseHTTPMiddleware):
    """
    Middleware global que inyecta trazabilidad en TODA la aplicación
    Versión CORREGIDA con tipos correctos y rutas de importación relativas
    """
    
=======
"""Middleware global de trazabilidad: un único log por petición."""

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
from ...Login.auth import ALGORITHM, JWT_AUDIENCE, JWT_ISSUER, get_secret_key


class ObservabilityMiddleware(BaseHTTPMiddleware):
    """Inyecta trace_id, escribe un log final y añade X-Trace-ID."""

>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
    def __init__(
        self,
        app,
        log_service,
        ws_publisher=None,
<<<<<<< HEAD
        exclude_paths: list = None
=======
        exclude_paths: Optional[list] = None,
>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
    ):
        super().__init__(app)
        self.log_service = log_service
        self.ws_publisher = ws_publisher
<<<<<<< HEAD
        self.exclude_paths = exclude_paths or ["/health", "/metrics", "/docs", "/redoc"]
    
    async def dispatch(self, request: Request, call_next):
        # 1. Verificar exclusión
        if any(request.url.path.startswith(p) for p in self.exclude_paths):
            return await call_next(request)
        
        # 2. Obtener o generar trace_id
        trace_id = self._get_trace_id(request)
        
        # 3. Crear contexto
        context = LogContext(request=request)
        context.trace_id = trace_id
        
        #  logica para Extraer User ID del  Token
        user_info = self._get_user_info(request)
        if user_info:
            context.user_id = user_info.get("user_id")
            context.user_role = user_info.get("role")

        # 4. Guardar en request.state
        request.state.log_context = context
        request.state.trace_id = trace_id
        
        # 5. Log de inicio
        start_time = time.time()
        
        start_log = LogFactory.create(
            level=LogLevel.INFO,
            category=LogCategory.SYSTEM,
            action="REQUEST_START",
            message=f"{request.method} {request.url.path}",
            context=context,
            metadata={
                "method": request.method,
                "path": request.url.path,
                "query_params": dict(request.query_params)
            }
        )
        
        self.log_service.write(start_log)
        
        # 6. Publicar WebSocket
        if self.ws_publisher:
            await self.ws_publisher.publish(start_log)
        
        # 7. Ejecutar request
        try:
            response = await call_next(request)
            
            # 8. Log de fin
            duration = time.time() - start_time
            
=======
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

>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
            end_log = LogFactory.create(
                level=LogLevel.INFO,
                category=LogCategory.SYSTEM,
                action="REQUEST_END",
<<<<<<< HEAD
                message=f"Status: {response.status_code}",
                context=context,
                metadata={
                    "status_code": response.status_code,
                    "duration_ms": round(duration * 1000, 2)
                }
            )
            
            self.log_service.write(end_log)
            
            # 9. Añadir header de trazabilidad
            response.headers["X-Trace-ID"] = trace_id
            
            return response
            
        except Exception as e:
            # 10. Log de error
            duration = time.time() - start_time
            
=======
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

>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
            error_log = LogFactory.create(
                level=LogLevel.ERROR,
                category=LogCategory.SYSTEM,
                action="REQUEST_ERROR",
<<<<<<< HEAD
                message=f"Error: {str(e)}",
                context=context,
                metadata={
                    "error_type": type(e).__name__,
                    "error_message": str(e),
                    "duration_ms": round(duration * 1000, 2)
                }
            )
            
            self.log_service.write(error_log)
            
            if self.ws_publisher:
                await self.ws_publisher.publish(error_log)
            
            raise
    
    def _get_trace_id(self, request: Request) -> str:
        """Obtiene trace_id de headers o genera uno nuevo"""
        trace_id = request.headers.get("X-Trace-ID")
        if not trace_id:
            trace_id = request.headers.get("X-Request-ID")
        if not trace_id:
            trace_id = generate_trace_id()
        return trace_id
    
    def _get_user_info(self, request: Request) -> dict:
        """Extrae informacion del usuario sin bloquear la peticion"""
        try:
            auth_header = request.headers.get("Authorization")
            if auth_header and auth_header.startswith("Bearer "):
                token = auth_header.split(" ")[1]
                # Aquí se debería implementar la lógica para decodificar el token
                # y extraer la información del usuario (user_id, roles, etc.)
                # Esto es solo un ejemplo simplificado
                payload = jwt.decode(token, options={"verify_signature": False})
            return {
                "user_id": payload.get("sub") or payload.get("id"),
                "role": payload.get("role")
            }
        except Exception:
         pass # Si el token es inválido, simplemente devolvemos null
        return None
=======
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
>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
