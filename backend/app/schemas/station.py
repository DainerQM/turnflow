import uuid
from typing import Annotated

from pydantic import BaseModel, StringConstraints

from app.core.constants import StationStatus

Name60 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]


class StationCreate(BaseModel):
    name: Name60


class StationOut(BaseModel):
    id: uuid.UUID
    name: str
    status: StationStatus
    current_ticket: str | None = None