import uuid
from typing import Annotated

from pydantic import BaseModel, StringConstraints

from app.core.constants import TicketStatus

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
