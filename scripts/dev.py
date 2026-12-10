"""Servidor de desarrollo sin ruido de WatchFiles.

Uvicorn acepta `reload_excludes` como lista, evitando que PowerShell expanda
los globs antes de pasarlos al ejecutable (problema de PS 5.1 con comandos
nativos).

Uso:  .venv\\Scripts\\python.exe scripts\\dev.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import uvicorn

# uvicorn necesita resolver "main:app" desde la raíz del proyecto.
RAIZ: Path = Path(__file__).resolve().parent.parent
PADRE: Path = RAIZ.parent
for ruta in (str(RAIZ), str(PADRE)):
    if ruta not in sys.path:
        sys.path.insert(0, ruta)

RELOAD_EXCLUDES: list[str] = [
    ".git/*",
    ".venv/*",
    "**/__pycache__/*",
    "docs/*",
    "tests/*",
]


def main() -> None:
    """Arranca la API con recarga automática y directorios excluidos."""
    # Igual que `fastapi dev main.py`: el directorio del proyecto actúa como
    # paquete, necesario porque main.py usa imports relativos (.core, .wiring).
    import_string: str = f"{RAIZ.name}.main:app"
    uvicorn.run(
        import_string,
        host="127.0.0.1",
        port=8000,
        reload=True,
        reload_excludes=RELOAD_EXCLUDES,
    )


if __name__ == "__main__":
    main()
