import uuid
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.constants import UserRole
from app.core.database import get_session
from app.core.exceptions import (
    ExpiredAccessTokenError,
    ForbiddenError,
    InvalidAccessTokenError,
    NotAuthenticatedError,
)
from app.core.security import TokenError, TokenExpiredError, decode_access_token
from app.services import auth_service

# auto_error=False: el error lo lanzamos nosotros, con el formato uniforme de la API.
bearer_scheme = HTTPBearer(auto_error=False, description="Token de acceso (JWT) del login")

DbSession = Annotated[AsyncSession, Depends(get_session)]


@dataclass(frozen=True)
class CurrentUser:
    id: uuid.UUID
    business_id: uuid.UUID
    email: str
    role: str


async def get_current_user(
    session: DbSession,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
) -> CurrentUser:
    if credentials is None:
        raise NotAuthenticatedError("Falta el token de acceso")
    try:
        user_id = decode_access_token(credentials.credentials)
    except TokenExpiredError as exc:
        raise ExpiredAccessTokenError("El token de acceso venció") from exc
    except TokenError as exc:
        raise InvalidAccessTokenError("Token de acceso inválido") from exc

    # El rol y el negocio salen de la base en cada petición, no del token:
    # así desactivar a alguien o cambiarle el rol surte efecto de inmediato.
    user = await auth_service.get_user(session, user_id)
    if user is None or not user.is_active:
        raise InvalidAccessTokenError("Token de acceso inválido")
    return CurrentUser(id=user.id, business_id=user.business_id, email=user.email, role=user.role)


def require_roles(*roles: UserRole):
    allowed = {role.value for role in roles}

    async def dependency(user: Annotated[CurrentUser, Depends(get_current_user)]) -> CurrentUser:
        if user.role not in allowed:
            raise ForbiddenError("No tienes permiso para esta acción")
        return user

    return dependency


AnyStaff = Annotated[CurrentUser, Depends(get_current_user)]
OwnerOnly = Annotated[CurrentUser, Depends(require_roles(UserRole.OWNER))]