"""Máquina de estados del turno. Python puro, sin dependencias de framework."""

from enum import StrEnum


class TicketStatus(StrEnum):
    WAITING = "waiting"
    CALLED = "called"
    IN_SERVICE = "in_service"
    COMPLETED = "completed"
    NO_SHOW = "no_show"
    CANCELLED = "cancelled"


MAX_REQUEUES = 1

ALLOWED_TRANSITIONS: dict[TicketStatus, frozenset[TicketStatus]] = {
    TicketStatus.WAITING: frozenset({TicketStatus.CALLED, TicketStatus.CANCELLED}),
    TicketStatus.CALLED: frozenset(
        {
            TicketStatus.IN_SERVICE,
            TicketStatus.NO_SHOW,
            TicketStatus.WAITING,  # reencolar, limitado por MAX_REQUEUES
            TicketStatus.CANCELLED,
        }
    ),
    TicketStatus.IN_SERVICE: frozenset({TicketStatus.COMPLETED, TicketStatus.CANCELLED}),
    TicketStatus.COMPLETED: frozenset(),
    TicketStatus.NO_SHOW: frozenset(),
    TicketStatus.CANCELLED: frozenset(),
}

TERMINAL_STATUSES = frozenset(
    status for status, targets in ALLOWED_TRANSITIONS.items() if not targets
)
ACTIVE_STATUSES = frozenset(set(TicketStatus) - TERMINAL_STATUSES)


class InvalidTransitionError(Exception):
    """La transición pedida no está permitida (HTTP 409 en la API)."""

    code = "invalid_transition"

    def __init__(self, current: TicketStatus, target: TicketStatus, reason: str | None = None):
        self.current = current
        self.target = target
        message = reason or f"No se puede pasar de {current.value} a {target.value}"
        super().__init__(message)


class RequeueLimitExceededError(InvalidTransitionError):
    """El turno ya fue reencolado el máximo de veces permitido."""

    code = "requeue_limit_exceeded"


def is_terminal(status: TicketStatus | str) -> bool:
    return TicketStatus(status) in TERMINAL_STATUSES


def allowed_targets(status: TicketStatus | str) -> frozenset[TicketStatus]:
    return ALLOWED_TRANSITIONS[TicketStatus(status)]


def validate_transition(
    current: TicketStatus | str,
    target: TicketStatus | str,
    *,
    requeue_count: int = 0,
) -> None:
    """Lanza InvalidTransitionError si la transición no es válida."""
    current = TicketStatus(current)
    target = TicketStatus(target)

    if target not in ALLOWED_TRANSITIONS[current]:
        raise InvalidTransitionError(current, target)

    is_requeue = current is TicketStatus.CALLED and target is TicketStatus.WAITING
    if is_requeue and requeue_count >= MAX_REQUEUES:
        raise RequeueLimitExceededError(
            current, target, "El turno ya fue reencolado el máximo de veces"
        )


def can_transition(
    current: TicketStatus | str,
    target: TicketStatus | str,
    *,
    requeue_count: int = 0,
) -> bool:
    try:
        validate_transition(current, target, requeue_count=requeue_count)
    except InvalidTransitionError:
        return False
    return True