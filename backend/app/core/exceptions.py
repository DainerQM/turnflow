"""Errores de negocio. La API los traduce a respuestas HTTP (status_code + code)."""


class AppError(Exception):
    code = "app_error"
    status_code = 400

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
