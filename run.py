"""Entrypoint ASGI.

Envuelve el proyecto como un paquete sintético (`inventario`) para que los
imports relativos de `main.py` y de los módulos funcionen con
`uvicorn run:app` sin renombrar la carpeta del proyecto (que tiene guiones).
"""

import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PACKAGE = "inventario"

pkg = sys.modules.get(PACKAGE)
if pkg is None:
    pkg = types.ModuleType(PACKAGE)
    sys.modules[PACKAGE] = pkg
pkg.__path__ = [str(ROOT)]

from inventario.main import app  # noqa: E402

__all__ = ["app"]


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("run:app", host="0.0.0.0", port=8000, reload=True)
