"""Manejo GLOBAL de excepciones con RFC 7807 (Problem Details).

TAREA 3: centraliza TODAS las respuestas de error para que cada módulo
responda igual ante el mismo tipo de fallo. Los 500 reales NUNCA exponen
detalles internos al cliente: se loguean con traceback y se devuelve un mensaje
genérico correlacionado con ``traceId``.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Dict

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError

try:  # importado como subpaquete del proyecto
    from ..domain.exceptions import (
        BusinessRuleError,
        DominioError,
        DuplicateEntityError,
        EntityNotFoundError,
        PermissionDeniedError,
    )
except ImportError:  # importado como paquete de primer nivel
    from shared.domain.exceptions import (
        BusinessRuleError,
        DominioError,
        DuplicateEntityError,
        EntityNotFoundError,
        PermissionDeniedError,
    )

try:
    from .trace import trace_id_actual
except ImportError:
    from shared.presentation.trace import trace_id_actual

logger: logging.Logger = logging.getLogger("inventario.errores")

BASE_URL: str = "https://api.miapp.com/errors"


def _timestamp() -> str:
    """Fecha UTC en formato ISO 8601 con sufijo Z."""
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _problem(
    request: Request,
    *,
    code: str,
    title: str,
    status: int,
    detail: str,
    headers: Dict[str, str] | None = None,
) -> JSONResponse:
    """Construye la respuesta RFC 7807 estándar del proyecto."""
    trace: str = trace_id_actual()
    cuerpo: Dict[str, Any] = {
        "type": f"{BASE_URL}/{code}",
        "title": title,
        "status": status,
        "detail": detail,
        "instance": request.url.path,
        "timestamp": _timestamp(),
        "traceId": trace,
    }
    cabeceras: Dict[str, str] = {**(headers or {}), "X-Request-ID": trace}
    return JSONResponse(status_code=status, content=cuerpo, headers=cabeceras)


async def _handler_dominio(request: Request, exc: DominioError) -> JSONResponse:
    """Traduce excepciones de dominio a su código HTTP correspondiente."""
    estados: Dict[type, int] = {
        EntityNotFoundError: 404,
        DuplicateEntityError: 409,
        PermissionDeniedError: 403,
        BusinessRuleError: 422,
    }
    estado: int = estados.get(type(exc), 400)
    return _problem(
        request,
        code=exc.codigo,
        title=exc.titulo,
        status=estado,
        detail=exc.detalle,
    )


async def _handler_validacion(request: Request, exc: RequestValidationError) -> JSONResponse:
    """Errores de validación Pydantic -> 422 con detalle legible."""
    detalles: str = "; ".join(
        ".".join(str(parte) for parte in error.get("loc", ())[1:])
        + f": {error.get('msg', 'inválido')}"
        for error in exc.errors()
    )
    logger.info("Validación fallida en %s: %s", request.url.path, detalles)
    return _problem(
        request,
        code="validation-error",
        title="Solicitud inválida",
        status=422,
        detail=detalles or "El cuerpo de la solicitud no es válido",
    )


async def _handler_http(request: Request, exc: HTTPException) -> JSONResponse:
    """Respeta los HTTPException existentes y los convierte a RFC 7807."""
    headers: Dict[str, str] | None = None
    if exc.status_code == 401:
        headers = {"WWW-Authenticate": 'Bearer realm="inventario-api"'}
    return _problem(
        request,
        code="http-error",
        title="Solicitud rechazada",
        status=exc.status_code,
        detail=str(exc.detail),
        headers=headers,
    )


async def _handler_integridad(request: Request, exc: IntegrityError) -> JSONResponse:
    """Violación de constraint (UNIQUE/FK) -> 409."""
    logger.warning("IntegrityError en %s: %s", request.url.path, exc.orig)
    return _problem(
        request,
        code="conflict",
        title="Conflicto de datos",
        status=409,
        detail="El recurso entra en conflicto con datos existentes",
    )


async def _handler_general(request: Request, exc: Exception) -> JSONResponse:
    """Excepción no controlada -> 500 genérico + log completo con traceback."""
    trace: str = trace_id_actual()
    logger.exception(
        "Error no controlado [traceId=%s] en %s %s",
        trace,
        request.method,
        request.url.path,
    )
    return _problem(
        request,
        code="internal-error",
        title="Error interno del servidor",
        status=500,
        detail="Ocurrió un error inesperado. Reporta el traceId al soporte.",
    )


def registrar_handlers(app: FastAPI) -> None:
    """Registra todos los handlers globales en la aplicación."""
    app.add_exception_handler(DominioError, _handler_dominio)
    app.add_exception_handler(RequestValidationError, _handler_validacion)
    app.add_exception_handler(HTTPException, _handler_http)
    app.add_exception_handler(IntegrityError, _handler_integridad)
    app.add_exception_handler(Exception, _handler_general)
