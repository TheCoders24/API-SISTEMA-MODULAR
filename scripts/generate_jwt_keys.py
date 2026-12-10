"""Genera el par de claves RSA para firmar JWT con RS256.

Crea `keys/jwt_private.pem` (firma, NUNCA se comparte) y
`keys/jwt_public.pem` (verificación, pública).

Uso:
    python scripts/generate_jwt_keys.py
    python scripts/generate_jwt_keys.py --force   # regenera (invalida tokens)
"""

import sys
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

ROOT = Path(__file__).resolve().parent.parent
KEYS_DIR = ROOT / "keys"
PRIVATE_PATH = KEYS_DIR / "jwt_private.pem"
PUBLIC_PATH = KEYS_DIR / "jwt_public.pem"

force = "--force" in sys.argv

if PRIVATE_PATH.exists() and PUBLIC_PATH.exists() and not force:
    print(f"Las claves ya existen en {KEYS_DIR} (usa --force para regenerar).")
    sys.exit(0)

KEYS_DIR.mkdir(parents=True, exist_ok=True)

key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

private_pem = key.private_bytes(
    encoding=serialization.Encoding.PEM,
    format=serialization.PrivateFormat.PKCS8,
    encryption_algorithm=serialization.NoEncryption(),
)
public_pem = key.public_key().public_bytes(
    encoding=serialization.Encoding.PEM,
    format=serialization.PublicFormat.SubjectPublicKeyInfo,
)

PRIVATE_PATH.write_bytes(private_pem)
PUBLIC_PATH.write_bytes(public_pem)

print("Claves RSA generadas:")
print(f"  privada: {PRIVATE_PATH}")
print(f"  pública: {PUBLIC_PATH}")
