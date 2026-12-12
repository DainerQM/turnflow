import uuid

from fastapi import APIRouter

from app.api.deps import AnyStaff, DbSession, OwnerOnly
from app.realtime import publisher
from app.realtime.events import Reason
from app.schemas.common import ErrorResponse
from app.schemas.station import StationCreate, StationOut
from app.services import operator_service

router = APIRouter(prefix="/operator/stations", tags=["operator · puestos"])

AUTH = {401: {"model": ErrorResponse}}
CHANGE = {**AUTH, 404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}}


@router.get("", response_model=list[StationOut], responses=AUTH)
async def list_stations(user: AnyStaff, session: DbSession):
    return await operator_service.list_stations(session, user.business_id)


@router.post(
    "",
    response_model=StationOut,
    status_code=201,
    responses={**AUTH, 403: {"model": ErrorResponse}, 409: {"model": ErrorResponse}},
)
async def create_station(body: StationCreate, user: OwnerOnly, session: DbSession):
    station = await operator_service.create_station(
        session, business_id=user.business_id, name=body.name
    )
    await session.commit()
    return station


@router.post("/{station_id}/pause", response_model=StationOut, responses=CHANGE)
async def pause_station(station_id: uuid.UUID, user: AnyStaff, session: DbSession):
    station = await operator_service.pause_station(
        session, business_id=user.business_id, station_id=station_id
    )
    await session.commit()
    await publisher.notify_business(session, user.business_id, Reason.STATION_PAUSED)
    return station


@router.post("/{station_id}/resume", response_model=StationOut, responses=CHANGE)
async def resume_station(station_id: uuid.UUID, user: AnyStaff, session: DbSession):
    station = await operator_service.resume_station(
        session, business_id=user.business_id, station_id=station_id
    )
    await session.commit()
    await publisher.notify_business(session, user.business_id, Reason.STATION_RESUMED)
    return station