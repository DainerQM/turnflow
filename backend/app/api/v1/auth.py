from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, Response

from app.api.deps import AnyStaff, DbSession
from app.core.config import get_settings
from app.core.exceptions import InvalidCredentialsError, InvalidRefreshTokenError, RateLimitedError
from app.core.rate_limit import limiter, rate_limited
from app.repositories import business_repository
from app.schemas.auth import (
    AuthResponse,
    BusinessSummary,
    LoginRequest,
    MeResponse,
    RegisterRequest,
    UserOut,
)
from app.schemas.common import ErrorResponse
from app.services import auth_service

router = APIRouter(prefix="/auth", tags=["auth"])

REFRESH_COOKIE = "refresh_token"
# La cookie solo viaja a /auth: no se envía en el resto de las peticiones.
COOKIE_PATH = "/api/v1/auth"

FAILED_LOGINS_PER_EMAIL = 5
FAILED_LOGIN_WINDOW = 900  # 15 minutos

AUTH_ERRORS = {401: {"model": ErrorResponse}}


def _set_refresh_cookie(response: Response, raw_token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        key=REFRESH_COOKIE,
        value=raw_token,
        max_age=settings.refresh_token_days * 86400,
        httponly=True,  # JavaScript no puede leerla: un XSS no se la lleva
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        path=COOKIE_PATH,
    )


def _clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(key=REFRESH_COOKIE, path=COOKIE_PATH)


def _auth_response(tokens: auth_service.IssuedTokens) -> AuthResponse:
    return AuthResponse(
        access_token=tokens.access_token,
        expires_in=tokens.expires_in,
        user=UserOut(id=tokens.user.id, email=tokens.user.email, role=tokens.user.role),
        business=BusinessSummary(code=tokens.business_code, name=tokens.business_name),
    )


@router.post(
    "/register",
    response_model=AuthResponse,
    status_code=201,
    dependencies=[Depends(rate_limited("register", 5, 3600))],
    responses={409: {"model": ErrorResponse}, 429: {"model": ErrorResponse}},
)
async def register(body: RegisterRequest, response: Response, session: DbSession):
    """Crea un local nuevo y a su dueño. Devuelve la sesión ya iniciada."""
    tokens = await auth_service.register_owner(
        session, business_name=body.business_name, email=body.email, password=body.password
    )
    await session.commit()
    _set_refresh_cookie(response, tokens.refresh_token)
    return _auth_response(tokens)


@router.post(
    "/login",
    response_model=AuthResponse,
    dependencies=[Depends(rate_limited("login", 20, 60))],
    responses={**AUTH_ERRORS, 403: {"model": ErrorResponse}, 429: {"model": ErrorResponse}},
)
async def login(body: LoginRequest, response: Response, session: DbSession):
    email = auth_service.normalize_email(body.email)
    failures_key = f"login-fail:{email}"
    # Bloqueo por correo tras varios fallos. Contrapartida: alguien puede bloquear a propósito
    # el login de otra persona durante 15 minutos; es el precio de frenar la fuerza bruta.
    retry = limiter.peek(failures_key, FAILED_LOGINS_PER_EMAIL, FAILED_LOGIN_WINDOW)
    if retry is not None:
        raise RateLimitedError(max(1, int(retry) + 1))
    try:
        tokens = await auth_service.login(session, email=email, password=body.password)
    except InvalidCredentialsError:
        limiter.record(failures_key)
        raise
    limiter.clear(failures_key)
    await session.commit()
    _set_refresh_cookie(response, tokens.refresh_token)
    return _auth_response(tokens)


@router.post("/refresh", response_model=AuthResponse, responses=AUTH_ERRORS)
async def refresh(
    response: Response,
    session: DbSession,
    refresh_token: Annotated[str | None, Cookie()] = None,
):
    """Canjea la cookie de refresco por un token de acceso nuevo (y una cookie nueva)."""
    if not refresh_token:
        raise InvalidRefreshTokenError("Falta la sesión")
    tokens = await auth_service.refresh(session, raw_token=refresh_token)
    await session.commit()
    _set_refresh_cookie(response, tokens.refresh_token)
    return _auth_response(tokens)


@router.post("/logout", status_code=204)
async def logout(session: DbSession, refresh_token: Annotated[str | None, Cookie()] = None):
    await auth_service.logout(session, raw_token=refresh_token)
    await session.commit()
    response = Response(status_code=204)
    _clear_refresh_cookie(response)
    return response


@router.get("/me", response_model=MeResponse, responses=AUTH_ERRORS)
async def me(user: AnyStaff, session: DbSession):
    business = await business_repository.get_by_id(session, user.business_id)
    return MeResponse(
        user=UserOut(id=user.id, email=user.email, role=user.role),
        business=BusinessSummary(code=business.code, name=business.name),
    )