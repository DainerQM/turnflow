import uuid

from pydantic import BaseModel


class ServicePublic(BaseModel):
    id: uuid.UUID
    name: str
    prefix: str
    avg_duration_min: int


class BusinessPublic(BaseModel):
    code: str
    name: str
    is_open: bool
    accepts_tickets: bool
    waiting_count: int
    services: list[ServicePublic]
