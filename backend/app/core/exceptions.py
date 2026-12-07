"""Errores de negocio. La API los traduce a respuestas HTTP (status_code + code)."""


class AppError(Exception):
    code = "app_error"
    status_code = 400
    headers: dict[str, str] = {}  # cabeceras HTTP extra (WWW-Authenticate, Retry-After...)

    def __init__(self, message: str | None = None) -> None:
        self.message = message or self.code
        super().__init__(self.message)


class NotFoundError(AppError):
    code = "not_found"
    status_code = 404


class BusinessNotFoundError(NotFoundError):
    code = "business_not_found"


class ServiceNotFoundError(NotFoundError):
    code = "service_not_found"


class StationNotFoundError(NotFoundError):
    code = "station_not_found"


class ConflictError(AppError):
    code = "conflict"
    status_code = 409


class BusinessClosedError(ConflictError):
    code = "business_closed"


class AlreadyHasActiveTicketError(ConflictError):
    code = "already_has_active_ticket"


class StationUnavailableError(ConflictError):
    code = "station_unavailable"


class StationBusyError(ConflictError):
    code = "station_busy"


class TicketNotFoundError(NotFoundError):
    code = "ticket_not_found"


class ActionNotAllowedError(ConflictError):
    code = "action_not_allowed"


class InvalidClientTokenError(AppError):
    code = "invalid_client_token"
    status_code = 403


# ---------- autenticación y permisos ----------


class UnauthorizedError(AppError):
    code = "unauthorized"
    status_code = 401
    headers = {"WWW-Authenticate": "Bearer"}


class NotAuthenticatedError(UnauthorizedError):
    code = "not_authenticated"


class InvalidAccessTokenError(UnauthorizedError):
    code = "invalid_token"


class ExpiredAccessTokenError(UnauthorizedError):
    code = "token_expired"


class InvalidCredentialsError(UnauthorizedError):
    code = "invalid_credentials"


class InvalidRefreshTokenError(UnauthorizedError):
    code = "invalid_refresh_token"


class ForbiddenError(AppError):
    code = "forbidden"
    status_code = 403


class AccountDisabledError(ForbiddenError):
    code = "account_disabled"


class RateLimitedError(AppError):
    code = "rate_limited"
    status_code = 429

    def __init__(self, retry_after: int) -> None:
        super().__init__(f"Demasiados intentos. Intenta de nuevo en {retry_after} segundos.")
        self.headers = {"Retry-After": str(retry_after)}


class EmailInUseError(ConflictError):
    code = "email_in_use"


class ServicePrefixInUseError(ConflictError):
    code = "prefix_in_use"


class StationNameInUseError(ConflictError):
    code = "station_name_in_use"