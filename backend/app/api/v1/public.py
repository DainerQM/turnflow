"""Endpoints del cliente: sin cuenta. El public_id del turno actúa como llave de acceso."""

from fastapi import APIRouter, Depends, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session
from app.core.rate_limit import rate_limited
from app.realtime import publisher
from app.realtime.events import Reason
from app.schemas.business import BusinessPublic
from app.schemas.common import ErrorResponse
from app.schemas.ticket import CancelTicketRequest, TakeTicketRequest, TicketSnapshot
from app.services import queue_service, ticket_service

router = APIRouter(prefix="/public", tags=["public"])

NOT_FOUND = {404: {"model": ErrorResponse}}
CONFLICT = {404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}}


@router.get("/businesses/{code}", response_model=BusinessPublic, responses=NOT_FOUND)
async def get_business(code: str, session: AsyncSession = Depends(get_session)):
    return await queue_service.get_business_public(session, code)


# 30 por minuto por IP: holgado a propósito. En redes móviles muchas personas comparten
# una misma IP pública, y no debemos bloquear a clientes reales de un mismo local.
@router.post(
    "/businesses/{code}/tickets",
    response_model=TicketSnapshot,
    status_code=201,
    dependencies=[Depends(rate_limited("take-ticket", 30, 60))],
    responses={**CONFLICT, 429: {"model": ErrorResponse}},
)
async def take_ticket(
    code: str, body: TakeTicketRequest, session: AsyncSession = Depends(get_session)
):
    created = await ticket_service.take_ticket(
        session,
        business_code=code,
        service_id=body.service_id,
        client_name=body.client_name,
        client_token=body.client_token,
    )
    await session.commit()  # primero se confirma; después se avisa y se lee
    await publisher.notify_by_code(session, code, Reason.TICKET_CREATED)
    return await queue_service.get_ticket_snapshot(session, created.public_id)


@router.get("/tickets/{public_id}", response_model=TicketSnapshot, responses=NOT_FOUND)
async def get_ticket(
    public_id: str, response: Response, session: AsyncSession = Depends(get_session)
):
    response.headers["Cache-Control"] = "no-store"  # el polling siempre debe ver lo último
    return await queue_service.get_ticket_snapshot(session, public_id)


@router.post(
    "/tickets/{public_id}/cancel",
    response_model=TicketSnapshot,
    responses={**CONFLICT, 403: {"model": ErrorResponse}},
)
async def cancel_ticket(
    public_id: str, body: CancelTicketRequest, session: AsyncSession = Depends(get_session)
):
    await ticket_service.cancel_by_client(
        session, public_id=public_id, client_token=body.client_token
    )
    await session.commit()
    await publisher.notify_by_ticket(session, public_id, Reason.TICKET_CANCELLED)
    return await queue_service.get_ticket_snapshot(session, public_id)