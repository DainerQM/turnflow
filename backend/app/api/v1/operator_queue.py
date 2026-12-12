import uuid

from fastapi import APIRouter, Response

from app.api.deps import AnyStaff, DbSession
from app.core.constants import TicketStatus
from app.realtime import publisher
from app.realtime.events import Reason
from app.schemas.common import ErrorResponse
from app.schemas.ticket import OperatorQueue, TicketActionOut
from app.services import operator_service

router = APIRouter(prefix="/operator", tags=["operator · fila"])


@router.get("/queue", response_model=OperatorQueue, responses={401: {"model": ErrorResponse}})
async def get_queue(user: AnyStaff, session: DbSession):
    """La fila de hoy: quién espera, quién está en atención y cómo están los puestos."""
    return await operator_service.get_queue(session, user.business_id)


@router.post(
    "/stations/{station_id}/call-next",
    response_model=TicketActionOut,
    responses={
        204: {"description": "No hay turnos esperando"},
        401: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
    },
)
async def call_next(station_id: uuid.UUID, user: AnyStaff, session: DbSession):
    called = await operator_service.call_next(
        session, business_id=user.business_id, station_id=station_id, actor_id=user.id
    )
    await session.commit()
    if called is None:
        return Response(status_code=204)  # nadie esperaba: nada cambió, nada que avisar
    await publisher.notify_business(session, user.business_id, Reason.TICKET_CALLED)
    return TicketActionOut(
        ticket_id=called.ticket_id,
        display_code=called.display_code,
        status=TicketStatus.CALLED,
        station_id=called.station_id,
        ticket_version=called.ticket_version,
        queue_version=called.queue_version,
    )