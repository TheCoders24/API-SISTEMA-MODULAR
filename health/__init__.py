"""Paquete de health checks (TAREA 2)."""

try:  # importado como subpaquete del proyecto
    from .router import router
except ImportError:  # importado como paquete de primer nivel
    from health.router import router

__all__ = ["router"]
