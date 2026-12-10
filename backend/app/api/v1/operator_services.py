from fastapi import APIRouter

from app.api.deps import AnyStaff, DbSession, OwnerOnly
from app.schemas.common import ErrorResponse
from app.schemas.service import ServiceCreate, ServiceOut
from app.services import operator_service

router = APIRouter(prefix="/operator/services", tags=["operator · servicios"])


@router.get("", response_model=list[ServiceOut], responses={401: {"model": ErrorResponse}})
async def list_services(user: AnyStaff, session: DbSession):
    return await operator_service.list_services(session, user.business_id)


@router.post(
    "",
    response_model=ServiceOut,
    status_code=201,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
    },
)
async def create_service(body: ServiceCreate, user: OwnerOnly, session: DbSession):
    service = await operator_service.create_service(
        session,
        business_id=user.business_id,
        name=body.name,
        prefix=body.prefix,
        avg_duration_min=body.avg_duration_min,
    )
    await session.commit()
    return service