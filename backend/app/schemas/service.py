import uuid
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints

Prefix = Annotated[str, StringConstraints(pattern=r"^[A-Z]{1,3}$")]
Name80 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


class ServiceCreate(BaseModel):
    name: Name80
    prefix: Prefix
    avg_duration_min: int = Field(default=15, ge=1, le=480)


class ServiceOut(BaseModel):
    id: uuid.UUID
    name: str
    prefix: str
    avg_duration_min: int
    is_active: bool