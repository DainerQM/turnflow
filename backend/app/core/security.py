"""Contraseñas (Argon2id), tokens de acceso (JWT) y tokens de refresco."""

import asyncio
import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from functools import lru_cache

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.core.config import get_settings

ALGORITHM = "HS256"  # fijo: nunca se lee del token (evita el ataque "alg: none")
ACCESS_TYPE = "access"
CLOCK_LEEWAY_SECONDS = 10


class TokenError(Exception):
    """El token no es válido."""


class TokenExpiredError(TokenError):
    """El token era válido pero ya venció."""


# ---------- contraseñas ----------


@lru_cache
def _hasher() -> PasswordHasher:
    s = get_settings()
    return PasswordHasher(
        time_cost=s.argon2_time_cost,
        memory_cost=s.argon2_memory_cost_kib,
        parallelism=s.argon2_parallelism,
    )


def hash_password(password: str) -> str:
    return _hasher().hash(password)


def verify_password(password: str, hashed: str) -> bool:
    try:
        return _hasher().verify(hashed, password)
    except (VerificationError, InvalidHashError):
        return False


# Argon2 es lento a propósito (decenas de ms): se ejecuta en un hilo para no frenar al servidor.
async def hash_password_async(password: str) -> str:
    return await asyncio.to_thread(hash_password, password)


async def verify_password_async(password: str, hashed: str) -> bool:
    return await asyncio.to_thread(verify_password, password, hashed)


@lru_cache
def dummy_hash() -> str:
    """Hash de relleno: se verifica cuando el correo no existe, para que tarde lo mismo."""
    return hash_password("relleno-para-igualar-tiempos")


# ---------- token de acceso (JWT, vida corta) ----------


def create_access_token(user_id: uuid.UUID, *, now: datetime | None = None) -> tuple[str, int]:
    """Devuelve (token, segundos de vida). El token solo identifica al usuario:
    el rol y el negocio se leen SIEMPRE de la base, nunca del token."""
    settings = get_settings()
    now = now or datetime.now(UTC)
    expires = now + timedelta(minutes=settings.access_token_minutes)
    payload = {
        "sub": str(user_id),
        "typ": ACCESS_TYPE,
        "iat": int(now.timestamp()),
        "exp": int(expires.timestamp()),
    }
    token = jwt.encode(payload, settings.jwt_secret, algorithm=ALGORITHM)
    return token, settings.access_token_minutes * 60


def decode_access_token(token: str) -> uuid.UUID:
    try:
        payload = jwt.decode(
            token,
            get_settings().jwt_secret,
            algorithms=[ALGORITHM],
            options={"require": ["exp", "iat", "sub", "typ"]},
            leeway=CLOCK_LEEWAY_SECONDS,
        )
    except jwt.ExpiredSignatureError as exc:
        raise TokenExpiredError() from exc
    except jwt.InvalidTokenError as exc:
        raise TokenError() from exc
    if payload.get("typ") != ACCESS_TYPE:
        raise TokenError()
    try:
        return uuid.UUID(str(payload["sub"]))
    except ValueError as exc:
        raise TokenError() from exc


# ---------- token de refresco (aleatorio, se guarda solo su hash) ----------


def hash_refresh_token(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def new_refresh_token() -> tuple[str, str]:
    """(token en claro para la cookie, hash para la base de datos)."""
    raw = secrets.token_urlsafe(48)
    return raw, hash_refresh_token(raw)