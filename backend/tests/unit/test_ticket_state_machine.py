import itertools

import pytest

from app.services.ticket_state_machine import (
    ACTIVE_STATUSES,
    MAX_REQUEUES,
    TERMINAL_STATUSES,
    InvalidTransitionError,
    RequeueLimitExceededError,
    TicketStatus,
    allowed_targets,
    can_transition,
    is_terminal,
    validate_transition,
)

W = TicketStatus.WAITING
C = TicketStatus.CALLED
I = TicketStatus.IN_SERVICE  # noqa: E741
D = TicketStatus.COMPLETED
N = TicketStatus.NO_SHOW
X = TicketStatus.CANCELLED

# Definidas a mano a propósito: la prueba no debe copiar la tabla del código.
VALID_TRANSITIONS = {(W, C), (W, X), (C, I), (C, N), (C, W), (C, X), (I, D), (I, X)}
ALL_PAIRS = list(itertools.product(TicketStatus, repeat=2))
INVALID_TRANSITIONS = [pair for pair in ALL_PAIRS if pair not in VALID_TRANSITIONS]


@pytest.mark.parametrize(("current", "target"), sorted(VALID_TRANSITIONS))
def test_valid_transitions_are_accepted(current, target):
    validate_transition(current, target)
    assert can_transition(current, target) is True


@pytest.mark.parametrize(("current", "target"), INVALID_TRANSITIONS)
def test_invalid_transitions_are_rejected(current, target):
    with pytest.raises(InvalidTransitionError) as exc:
        validate_transition(current, target)
    assert exc.value.code == "invalid_transition"
    assert can_transition(current, target) is False


def test_the_table_covers_every_pair():
    assert len(VALID_TRANSITIONS) + len(INVALID_TRANSITIONS) == len(TicketStatus) ** 2


@pytest.mark.parametrize("terminal", [D, N, X])
def test_terminal_statuses_have_no_exits(terminal):
    assert is_terminal(terminal)
    assert allowed_targets(terminal) == frozenset()


def test_terminal_and_active_statuses_partition_all_states():
    assert TERMINAL_STATUSES == {D, N, X}
    assert ACTIVE_STATUSES == {W, C, I}


def test_requeue_is_allowed_below_the_limit():
    validate_transition(C, W, requeue_count=0)


def test_requeue_is_rejected_at_the_limit():
    with pytest.raises(RequeueLimitExceededError) as exc:
        validate_transition(C, W, requeue_count=MAX_REQUEUES)
    assert exc.value.code == "requeue_limit_exceeded"


def test_requeue_limit_does_not_affect_other_transitions():
    validate_transition(C, I, requeue_count=MAX_REQUEUES)
    validate_transition(C, N, requeue_count=MAX_REQUEUES)


def test_accepts_plain_strings_like_the_database_returns():
    validate_transition("waiting", "called")
    with pytest.raises(InvalidTransitionError):
        validate_transition("completed", "called")


def test_unknown_status_raises_value_error():
    with pytest.raises(ValueError):
        validate_transition("waiting", "volando")