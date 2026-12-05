import uuid
from datetime import date

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import DailyCounter


async def next_number(
    session: AsyncSession,
    *,
    business_id: uuid.UUID,
    service_id: uuid.UUID,
    service_date: date,
) -> int:
    """Siguiente número del día, de forma atómica (INSERT ... ON CONFLICT DO UPDATE).

    Si dos transacciones piden número a la vez, la segunda espera a la primera:
    nunca reciben el mismo valor. Si la transacción se revierte, el número no se pierde.
    """
    stmt = (
        insert(DailyCounter)
        .values(
            business_id=business_id,
            service_id=service_id,
            service_date=service_date,
            last_number=1,
        )
        .on_conflict_do_update(
            index_elements=["business_id", "service_id", "service_date"],
            set_={"last_number": DailyCounter.last_number + 1},
        )
        .returning(DailyCounter.last_number)
    )
    return (await session.execute(stmt)).scalar_one()
