"""Avisa a las pantallas conectadas de que la fila de un local cambió.

Se llama DESPUÉS del commit. Nunca lanza error: la operación ya quedó guardada, y un fallo
al avisar no debe convertir una petición exitosa en un 500.
"""

import logging
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.realtime import events
from app.realtime.connection_manager import manager
from app.repositories import business_repository, ticket_repository

logger = logging.getLogger(__name__)


async def notify_business(
    session: AsyncSession, business_id: uuid.UUID, reason: events.Reason
) -> None:
    try:
        if manager.count(business_id) == 0:
            return  # nadie escuchando este local: no vale la pena ni consultar
        business = await business_repository.get_by_id(session, business_id)
        if business is not None:
            message = events.queue_updated(business_id, business.queue_version, reason)
            manager.publish(business_id, message)
    except Exception:
        logger.exception("No se pudo avisar del cambio de la fila")


async def notify_by_code(session: AsyncSession, code: str, reason: events.Reason) -> None:
    """Para los endpoints del cliente, que conocen el código del local y no su id."""
    try:
        if manager.count() == 0:
            return
        business = await business_repository.get_by_code(session, code)
    except Exception:
        logger.exception("No se pudo avisar del cambio de la fila")
        return
    if business is not None:
        await notify_business(session, business.id, reason)


async def notify_by_ticket(session: AsyncSession, public_id: str, reason: events.Reason) -> None:
    """Para cuando el cliente cancela: solo conocemos el public_id de su turno."""
    try:
        if manager.count() == 0:
            return
        ticket = await ticket_repository.get_by_public_id(session, public_id)
    except Exception:
        logger.exception("No se pudo avisar del cambio de la fila")
        return
    if ticket is not None:
        await notify_business(session, ticket.business_id, reason)