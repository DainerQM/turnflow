"""Registro, inicio de sesión y renovación de sesiones.

Nota sobre commits: este módulo hace UN commit propio (la detección de reutilización
del refresh token). Hay que confirmar ese cambio antes de lanzar el error; si no, la
reversión de la petición lo deshacería.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import security
from app.core.config import get_settings
from app.core.constants import UserRole
from app.core.exceptions import (
    AccountDisabledError,
    BusinessNotFoundError,
    EmailInUseError,
    InvalidCredentialsError,
    InvalidRefreshTokenError,
)
from app.repositories import business_repository, refresh_token_repository, user_repository
from app.services.code_generator import generate_business_code, slugify

EMAIL_INDEX = "uq_users_email_lower"
MAX_CODE_ATTEMPTS = 5


@dataclass(frozen=True)
class AuthUser:
    id: uuid.UUID
    business_id: uuid.UUID
    email: str
    role: str
    is_active: bool


@dataclass(frozen=True)
class IssuedTokens:
    access_token: str
    expires_in: int
    refresh_token: str  # en claro: solo viaja en la cookie, nunca se guarda así
    user: AuthUser
    business_code: str
    business_name: str


def normalize_email(email: str) -> str:
    return email.strip().lower()


def _to_user(row) -> AuthUser:
    return AuthUser(
        id=row.id, business_id=row.business_id, email=row.email, role=row.role, is_active=row.is_active
    )


async def get_user(session: AsyncSession, user_id: uuid.UUID) -> AuthUser | None:
    row = await user_repository.get_by_id(session, user_id)
    return _to_user(row) if row else None


async def _issue_tokens(session: AsyncSession, user: AuthUser) -> IssuedTokens:
    business = await business_repository.get_by_id(session, user.business_id)
    if business is None:
        raise BusinessNotFoundError()
    access_token, expires_in = security.create_access_token(user.id)
    raw_refresh, refresh_hash = security.new_refresh_token()
    await refresh_token_repository.add(
        session,
        user_id=user.id,
        token_hash=refresh_hash,
        expires_at=datetime.now(UTC) + timedelta(days=get_settings().refresh_token_days),
    )
    return IssuedTokens(
        access_token=access_token,
        expires_in=expires_in,
        refresh_token=raw_refresh,
        user=user,
        business_code=business.code,
        business_name=business.name,
    )


async def _insert_user(
    session: AsyncSession, *, business_id: uuid.UUID, email: str, password: str, role: UserRole
) -> AuthUser:
    password_hash = await security.hash_password_async(password)
    try:
        async with session.begin_nested():
            user = await user_repository.insert(
                session,
                business_id=business_id,
                email=email,
                password_hash=password_hash,
                role=role.value,
            )
    except IntegrityError as exc:
        if EMAIL_INDEX in str(exc):  # dos registros simultáneos con el mismo correo
            raise EmailInUseError() from exc
        raise
    return AuthUser(
        id=user.id, business_id=business_id, email=email, role=role.value, is_active=True
    )


async def _create_business(session: AsyncSession, name: str):
    for _ in range(MAX_CODE_ATTEMPTS):
        code = generate_business_code()
        try:
            async with session.begin_nested():
                return await business_repository.create(
                    session, code=code, name=name, slug=f"{slugify(name)}-{code.lower()}"
                )
        except IntegrityError as exc:
            if "uq_businesses_code" in str(exc) or "uq_businesses_slug" in str(exc):
                continue  # el código ya existía: se prueba otro
            raise
    raise RuntimeError("No se pudo generar un código de local único")


async def register_owner(
    session: AsyncSession, *, business_name: str, email: str, password: str
) -> IssuedTokens:
    email = normalize_email(email)
    if await user_repository.get_by_email(session, email):
        raise EmailInUseError()
    business = await _create_business(session, business_name.strip())
    user = await _insert_user(
        session, business_id=business.id, email=email, password=password, role=UserRole.OWNER
    )
    return await _issue_tokens(session, user)


async def create_operator(
    session: AsyncSession, *, business_id: uuid.UUID, email: str, password: str
) -> AuthUser:
    email = normalize_email(email)
    if await user_repository.get_by_email(session, email):
        raise EmailInUseError()
    return await _insert_user(
        session, business_id=business_id, email=email, password=password, role=UserRole.OPERATOR
    )


async def login(session: AsyncSession, *, email: str, password: str) -> IssuedTokens:
    row = await user_repository.get_by_email(session, normalize_email(email))
    if row is None:
        # Se hace el mismo trabajo que con un usuario real: no se puede averiguar
        # qué correos existen midiendo cuánto tarda la respuesta.
        await security.verify_password_async(password, security.dummy_hash())
        raise InvalidCredentialsError()
    if not await security.verify_password_async(password, row.password_hash):
        raise InvalidCredentialsError()
    if not row.is_active:
        raise AccountDisabledError()
    return await _issue_tokens(session, _to_user(row))


async def refresh(session: AsyncSession, *, raw_token: str) -> IssuedTokens:
    """Canjea un refresh token por uno nuevo (rotación). Cada token sirve UNA sola vez."""
    token = await refresh_token_repository.get_for_update(
        session, security.hash_refresh_token(raw_token)
    )
    if token is None:
        raise InvalidRefreshTokenError()

    if token.revoked_at is not None:
        # Alguien presentó un token que ya se había canjeado: o un atacante lo copió, o el
        # dueño legítimo. No hay forma de saber cuál, así que se cierran TODAS las sesiones.
        await refresh_token_repository.revoke_all_for_user(session, token.user_id)
        await session.commit()
        raise InvalidRefreshTokenError()

    if token.expires_at <= datetime.now(UTC):
        raise InvalidRefreshTokenError()

    user = await get_user(session, token.user_id)
    if user is None or not user.is_active:
        await refresh_token_repository.revoke(session, token.id)
        await session.commit()
        raise InvalidRefreshTokenError()

    await refresh_token_repository.revoke(session, token.id)
    return await _issue_tokens(session, user)


async def logout(session: AsyncSession, *, raw_token: str | None) -> None:
    """Idempotente: cerrar una sesión que no existe o ya está cerrada no es un error."""
    if not raw_token:
        return
    token = await refresh_token_repository.get_for_update(
        session, security.hash_refresh_token(raw_token)
    )
    if token is not None:
        await refresh_token_repository.revoke(session, token.id)