"""Pruebas de rotación de claves JWT (JWKS con clave pública anterior)."""

from datetime import datetime, timedelta, timezone

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from jose import JWTError, jwt


def _escribir_par(clave_dir, nombre):
    clave_dir.mkdir(parents=True, exist_ok=True)
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    priv = clave_dir / f"{nombre}_private.pem"
    pub = clave_dir / f"{nombre}_public.pem"
    priv.write_bytes(
        key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        )
    )
    pub.write_bytes(
        key.public_key().public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        )
    )
    return priv, pub


def _token(priv_path, kid, auth):
    now = datetime.now(timezone.utc)
    payload = {
        "sub": "42",
        "email": "x@pytest-example.com",
        "nombre": "X",
        "is_active": True,
        "roles": ["admin"],
        "env": auth.ENV,
        "iss": auth.JWT_ISSUER,
        "aud": auth.JWT_AUDIENCE,
        "jti": "jti-test",
        "exp": now + timedelta(minutes=5),
        "iat": now,
        "type": "access",
    }
    return jwt.encode(
        payload,
        priv_path.read_text(encoding="utf-8"),
        algorithm=auth.ALGORITHM,
        headers={"kid": kid},
    )


@pytest.fixture(autouse=True)
def _limpiar_caches_jwt():
    yield
    from inventario.Login import auth

    for fn in (auth.get_private_key, auth.get_public_key, auth.get_kid):
        fn.cache_clear()


def test_rotacion_mantiene_tokens_anteriores_validos(tmp_path, monkeypatch):
    from inventario.core.config import settings
    from inventario.Login import auth

    dir_a = tmp_path / "a"
    dir_b = tmp_path
    priv_a, pub_a = _escribir_par(dir_a, "jwt")
    priv_b, pub_b = _escribir_par(dir_b, "jwt")

    monkeypatch.setattr(settings, "JWT_PRIVATE_KEY_PATH", str(priv_a))
    monkeypatch.setattr(settings, "JWT_PUBLIC_KEY_PATH", str(pub_a))
    for fn in (auth.get_private_key, auth.get_public_key, auth.get_kid):
        fn.cache_clear()
    old_kid = auth.get_kid()
    token_anterior = _token(priv_a, old_kid, auth)

    previous = dir_b / f"jwt_public.previous.{old_kid}.pem"
    previous.write_text(pub_a.read_text(encoding="utf-8"), encoding="utf-8")

    monkeypatch.setattr(settings, "JWT_PRIVATE_KEY_PATH", str(priv_b))
    monkeypatch.setattr(settings, "JWT_PUBLIC_KEY_PATH", str(pub_b))
    for fn in (auth.get_private_key, auth.get_public_key, auth.get_kid):
        fn.cache_clear()

    kids = {k["kid"] for k in auth.build_jwks()["keys"]}
    assert {old_kid, auth.get_kid()} <= kids

    assert auth.decode_jwt(token_anterior)["sub"] == "42"
    token_nuevo = _token(priv_b, auth.get_kid(), auth)
    assert auth.decode_jwt(token_nuevo)["sub"] == "42"

    previous.unlink()
    with pytest.raises(JWTError):
        auth.decode_jwt(token_anterior)
