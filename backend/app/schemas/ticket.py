import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, StringConstraints

from app.core.constants import TicketStatus
from app.schemas.business import BusinessState
from app.schemas.station import StationOut

# El dispositivo genera su identificador (aleatorio, largo) y lo guarda en el navegador.
ClientToken = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{16,64}$")]
ClientName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]


class TakeTicketRequest(BaseModel):
    service_id: uuid.UUID
    client_name: ClientName
    client_token: ClientToken


class CancelTicketRequest(BaseModel):
    client_token: ClientToken


class ServiceRef(BaseModel):
    id: uuid.UUID
    name: str


class StationRef(BaseModel):
    id: uuid.UUID
    name: str


class TicketSnapshot(BaseModel):
    """Lo que ve el cliente. Nunca incluye datos de otros clientes."""

    public_id: str
    display_code: str
    status: TicketStatus
    service: ServiceRef
    station: StationRef | None
    current_number: str | None
    ahead: int
    estimated_wait_min: int | None
    version: int


class TicketActionOut(BaseModel):
    """Resultado de una acción del operador sobre un turno."""

    ticket_id: uuid.UUID
    display_code: str
    status: TicketStatus
    station_id: uuid.UUID | None
    ticket_version: int
    queue_version: int


class OperatorTicket(BaseModel):
    """Un turno tal como lo ve el personal (incluye el nombre del cliente)."""

    id: uuid.UUID
    display_code: str
    status: TicketStatus
    client_name: str
    service_name: str
    priority: int
    requeue_count: int
    created_at: datetime
    called_at: datetime | None
    started_at: datetime | None
    station: StationRef | None


class OperatorQueue(BaseModel):
    business: BusinessState
    waiting: list[OperatorTicket]
    in_progress: list[OperatorTicket]
    stations: list[StationOut]
    version: int