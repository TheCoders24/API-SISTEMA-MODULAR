"""Rota el par de claves RSA de firma JWT sin invalidar tokens en vuelo.

Qué hace:
1. Calcula el ``kid`` de la clave pública actual.
2. La conserva como ``jwt_public.previous.<kid>.pem`` en el mismo directorio,
   de modo que el JWKS la siga publicando y los tokens ya emitidos sigan
   validando durante la transición (el frontend refresca el JWKS por ``kid``).
3. Genera un nuevo par ``jwt_private.pem`` / ``jwt_public.pem``.

Uso:
    python scripts/rotate_jwt_keys.py            # rota y conserva la anterior
    python scripts/rotate_jwt_keys.py --prune    # borra claves públicas anteriores

Tras rotar, reinicia la API. Cuando el tiempo máximo de vida de los tokens
haya pasado, ejecuta ``--prune`` para retirar la clave anterior del JWKS.
"""

from __future__ import annotations

import base64
import hashlib
import sys
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

ROOT = Path(__file__).resolve().parent.parent
KEYS_DIR = ROOT / "keys"
PRIVATE_PATH = KEYS_DIR / "jwt_private.pem"
PUBLIC_PATH = KEYS_DIR / "jwt_public.pem"


def _kid_for_public_key(public_pem: str) -> str:
    digest = hashlib.sha256(public_pem.encode("utf-8")).digest()
    return base64.urlsafe_b64encode(digest).decode().rstrip("=")[:16]


def _previous_files() -> list[Path]:
    return sorted(KEYS_DIR.glob(f"{PUBLIC_PATH.stem}.previous.*.pem"))


def _prune() -> None:
    for path in _previous_files():
        path.unlink()
        print(f"  eliminada: {path}")
    print("Claves públicas anteriores retiradas del JWKS.")


def _rotate() -> None:
    if not PRIVATE_PATH.exists() or not PUBLIC_PATH.exists():
        print(
            "No hay claves actuales. Genera primero con: "
            "python scripts/generate_jwt_keys.py"
        )
        sys.exit(1)

    public_pem = PUBLIC_PATH.read_text(encoding="utf-8")
    old_kid = _kid_for_public_key(public_pem)
    previous_path = KEYS_DIR / f"{PUBLIC_PATH.stem}.previous.{old_kid}.pem"
    if not previous_path.exists():
        previous_path.write_text(public_pem, encoding="utf-8")
        print(f"Clave pública anterior conservada: {previous_path.name}")

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    PRIVATE_PATH.write_bytes(
        key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        )
    )
    PUBLIC_PATH.write_bytes(
        key.public_key().public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        )
    )
    print("Nuevo par RSA generado:")
    print(f"  privada: {PRIVATE_PATH}")
    print(f"  pública: {PUBLIC_PATH}")
    print(
        "Reinicia la API. Los tokens firmados con la clave anterior siguen "
        "siendo válidos hasta ejecutar `python scripts/rotate_jwt_keys.py --prune`."
    )


if __name__ == "__main__":
    if "--prune" in sys.argv:
        _prune()
    else:
        _rotate()
