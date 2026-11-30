"""Capa de presentación compartida (handlers, trazas)."""

try:
    from .exception_handlers import registrar_handlers
except ImportError:
    from shared.presentation.exception_handlers import registrar_handlers

__all__ = ["registrar_handlers"]
