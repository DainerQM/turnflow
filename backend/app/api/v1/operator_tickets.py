import uuid

from fastapi import APIRouter

from app.api.deps import AnyStaff, DbSession
from app.realtime import publisher
from app.realtime.events import Reason
from app.schemas.common import ErrorResponse
from app.schemas.ticket import TicketActionOut
from app.services import ticket_service

router = APIRouter(prefix="/operator/tickets", tags=["operator · turnos"])

RESPONSES = {
    401: {"model": ErrorResponse},
    404: {"model": ErrorResponse},
    409: {"model": ErrorResponse},
}


def _out(update: ticket_service.TicketUpdate) -> TicketActionOut:
    return TicketActionOut(
        ticket_id=update.ticket_id,
        display_code=update.display_code,
        status=update.status,
        station_id=update.station_id,
        ticket_version=update.ticket_version,
        queue_version=update.queue_version,
    )


@router.post("/{ticket_id}/start", response_model=TicketActionOut, responses=RESPONSES)
async def start(ticket_id: uuid.UUID, user: AnyStaff, session: DbSession):
    """El cliente se presentó: called → in_service."""
    update = await ticket_service.start_service(
        session, business_id=user.business_id, ticket_id=ticket_id, actor_id=user.id
    )
    await session.commit()
    await publisher.notify_business(session, user.business_id, Reason.TICKET_STARTED)
    return _out(update)


@router.post("/{ticket_id}/complete", response_model=TicketActionOut, responses=RESPONSES)
async def complete(ticket_id: uuid.UUID, user: AnyStaff, session: DbSession):
    """Terminó la atención: in_service → completed. El puesto queda libre."""
    update = await ticket_service.complete_service(
        session, business_id=user.business_id, ticket_id=ticket_id, actor_id=user.id
    )
    await session.commit()
    await publisher.notify_business(session, user.business_id, Reason.TICKET_COMPLETED)
    return _out(update)


@router.post("/{ticket_id}/no-show", response_model=TicketActionOut, responses=RESPONSES)
async def no_show(ticket_id: uuid.UUID, user: AnyStaff, session: DbSession):
    """No se presentó: called → no_show. El puesto queda libre."""
    update = await ticket_service.mark_no_show(
        session, business_id=user.business_id, ticket_id=ticket_id, actor_id=user.id
    )
    await session.commit()
    await publisher.notify_business(session, user.business_id, Reason.TICKET_NO_SHOW)
    return _out(update)


@router.post("/{ticket_id}/requeue", response_model=TicketActionOut, responses=RESPONSES)
async def requeue(ticket_id: uuid.UUID, user: AnyStaff, session: DbSession):
    """Lo devuelve a la fila, detrás de los demás (solo una vez por turno)."""
    update = await ticket_service.requeue_ticket(
        session, business_id=user.business_id, ticket_id=ticket_id, actor_id=user.id
    )
    await session.commit()
    await publisher.notify_business(session, user.business_id, Reason.TICKET_REQUEUED)
    return _out(update)


@router.post("/{ticket_id}/cancel", response_model=TicketActionOut, responses=RESPONSES)
async def cancel(ticket_id: uuid.UUID, user: AnyStaff, session: DbSession):
    update = await ticket_service.cancel_ticket(
        session, business_id=user.business_id, ticket_id=ticket_id, actor_id=user.id
    )
    await session.commit()
    await publisher.notify_business(session, user.business_id, Reason.TICKET_CANCELLED)
    return _out(update)