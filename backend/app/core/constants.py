from enum import StrEnum


class TicketStatus(StrEnum):
    WAITING = "waiting"
    CALLED = "called"
    IN_SERVICE = "in_service"
    COMPLETED = "completed"
    NO_SHOW = "no_show"
    CANCELLED = "cancelled"


class StationStatus(StrEnum):
    AVAILABLE = "available"
    BUSY = "busy"
    PAUSED = "paused"
    OFFLINE = "offline"


class UserRole(StrEnum):
    OWNER = "owner"
    OPERATOR = "operator"


class ActorType(StrEnum):
    CLIENT = "client"
    OPERATOR = "operator"
    SYSTEM = "system"