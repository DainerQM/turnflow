import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from argon2 import PasswordHasher

from app.core import security
from app.core.config import DEFAULT_JWT_SECRET, Settings, get_settings
from app.core.security import (
    TokenError,
    TokenExpiredError,
    create_access_token,
    decode_access_token,
    hash_password,
    hash_refresh_token,
    new_refresh_token,
    verify_password,
)


@pytest.fixture(autouse=True)
def _fast_hasher(monkeypatch):
    fast = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1)
    monkeypatch.setattr(security, "_hasher", lambda: fast)


def _forge(payload: dict, *, secret: str | None = None, algorithm: str = "HS256") -> str:
    return jwt.encode(payload, secret or get_settings().jwt_secret, algorithm=algorithm)


def _claims(**overrides) -> dict:
    now = int(datetime.now(UTC).timestamp())
    claims = {"sub": str(uuid.uuid4()), "typ": "access", "iat": now, "exp": now + 600}
    claims.update(overrides)
    return {k: v for k, v in claims.items() if v is not None}


# ---------- contraseñas ----------


def test_password_hash_is_argon2id_and_never_the_plain_text():
    hashed = hash_password("mi-clave-larga-123")
    assert hashed.startswith("$argon2id$")
    assert "mi-clave-larga-123" not in hashed


def test_same_password_gets_a_different_hash_each_time():
    assert hash_password("misma-clave-123") != hash_password("misma-clave-123")


def test_verify_password_accepts_only_the_right_one():
    hashed = hash_password("la-correcta-123")
    assert verify_password("la-correcta-123", hashed) is True
    assert verify_password("la-incorrecta-123", hashed) is False


@pytest.mark.parametrize("garbage", ["", "no-es-un-hash", "$argon2id$v=19$roto"])
def test_verify_password_rejects_corrupt_hashes_without_crashing(garbage):
    assert verify_password("cualquiera", garbage) is False


# ---------- token de acceso ----------


def test_access_token_roundtrip_returns_the_same_user():
    user_id = uuid.uuid4()
    token, expires_in = create_access_token(user_id)
    assert decode_access_token(token) == user_id
    assert expires_in == get_settings().access_token_minutes * 60


def test_access_token_carries_no_role_or_business():
    token, _ = create_access_token(uuid.uuid4())
    payload = jwt.decode(token, options={"verify_signature": False})
    assert set(payload) == {"sub", "typ", "iat", "exp"}


def test_expired_token_is_reported_as_expired():
    past = int(datetime.now(UTC).timestamp()) - 3600
    token = _forge(_claims(iat=past - 600, exp=past))
    with pytest.raises(TokenExpiredError):
        decode_access_token(token)


def test_token_signed_with_another_secret_is_rejected():
    with pytest.raises(TokenError):
        decode_access_token(_forge(_claims(), secret="x" * 40))


def test_tampered_payload_is_rejected():
    token = _forge(_claims())
    header, _, signature = token.split(".")
    forged_payload = jwt.utils.base64url_encode(
        b'{"sub":"%s","typ":"access","iat":1,"exp":9999999999}' % str(uuid.uuid4()).encode()
    ).decode()
    with pytest.raises(TokenError):
        decode_access_token(f"{header}.{forged_payload}.{signature}")


def test_unsigned_token_with_alg_none_is_rejected():
    token = jwt.encode(_claims(), key="", algorithm="none")
    with pytest.raises(TokenError):
        decode_access_token(token)


@pytest.mark.parametrize("missing", ["exp", "iat", "sub", "typ"])
def test_token_missing_a_required_claim_is_rejected(missing):
    with pytest.raises(TokenError):
        decode_access_token(_forge(_claims(**{missing: None})))


def test_token_of_another_type_is_rejected():
    with pytest.raises(TokenError):
        decode_access_token(_forge(_claims(typ="refresh")))


def test_token_with_a_non_uuid_subject_is_rejected():
    with pytest.raises(TokenError):
        decode_access_token(_forge(_claims(sub="no-es-un-uuid")))


@pytest.mark.parametrize("garbage", ["", "abc", "a.b.c", "Bearer xyz"])
def test_garbage_is_rejected(garbage):
    with pytest.raises(TokenError):
        decode_access_token(garbage)


# ---------- token de refresco ----------


def test_refresh_tokens_are_random_and_stored_hashed():
    raw1, hash1 = new_refresh_token()
    raw2, hash2 = new_refresh_token()
    assert raw1 != raw2
    assert len(raw1) >= 60
    assert hash1 == hash_refresh_token(raw1)
    assert hash1 != raw1 and len(hash1) == 64


# ---------- configuración de producción ----------


def _production(**overrides) -> Settings:
    base = {
        "environment": "production",
        "jwt_secret": "k" * 48,
        "cookie_secure": True,
        "rate_limit_enabled": True,
    }
    base.update(overrides)
    return Settings(_env_file=None, **base)


def test_production_with_safe_settings_starts():
    _production().check_production_safety()


@pytest.mark.parametrize(
    ("overrides", "fragment"),
    [
        ({"jwt_secret": DEFAULT_JWT_SECRET}, "JWT_SECRET"),
        ({"jwt_secret": "corta"}, "JWT_SECRET"),
        ({"jwt_secret": "cambia-esto-por-una-clave-larga-y-aleatoria"}, "JWT_SECRET"),
        ({"cookie_secure": False}, "COOKIE_SECURE"),
        ({"rate_limit_enabled": False}, "RATE_LIMIT_ENABLED"),
    ],
)
def test_production_refuses_to_start_with_unsafe_settings(overrides, fragment):
    with pytest.raises(RuntimeError, match=fragment):
        _production(**overrides).check_production_safety()


def test_development_accepts_the_example_settings():
    Settings(_env_file=None, environment="development").check_production_safety()