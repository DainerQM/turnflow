from fastapi import APIRouter

from app.api.deps import AnyStaff, DbSession, OwnerOnly
from app.realtime import publisher
from app.realtime.events import Reason
from app.schemas.auth import CreateOperatorRequest, OperatorUserOut
from app.schemas.business import BusinessState
from app.schemas.common import ErrorResponse
from app.services import auth_service, operator_service

router = APIRouter(prefix="/operator", tags=["operator · local"])

AUTH = {401: {"model": ErrorResponse}}
OWNER = {**AUTH, 403: {"model": ErrorResponse}}


@router.get("/business", response_model=BusinessState, responses=AUTH)
async def get_business(user: AnyStaff, session: DbSession):
    return await operator_service.get_business_state(session, user.business_id)


@router.post("/business/open", response_model=BusinessState, responses=AUTH)
async def open_business(user: AnyStaff, session: DbSession):
    state = await operator_service.update_business_flags(session, user.business_id, is_open=True)
    await session.commit()
    await publisher.notify_business(session, user.business_id, Reason.BUSINESS_OPENED)
    return state


@router.post("/business/close", response_model=BusinessState, responses=AUTH)
async def close_business(user: AnyStaff, session: DbSession):
    state = await operator_service.update_business_flags(session, user.business_id, is_open=False)
    await session.commit()
    await publisher.notify_business(session, user.business_id, Reason.BUSINESS_CLOSED)
    return state


@router.post("/business/pause-intake", response_model=BusinessState, responses=AUTH)
async def pause_intake(user: AnyStaff, session: DbSession):
    """Deja de aceptar turnos nuevos sin cerrar: los que ya esperan siguen su curso."""
    state = await operator_service.update_business_flags(
        session, user.business_id, accepts_tickets=False
    )
    await session.commit()
    await publisher.notify_business(session, user.business_id, Reason.INTAKE_PAUSED)
    return state


@router.post("/business/resume-intake", response_model=BusinessState, responses=AUTH)
async def resume_intake(user: AnyStaff, session: DbSession):
    state = await operator_service.update_business_flags(
        session, user.business_id, accepts_tickets=True
    )
    await session.commit()
    await publisher.notify_business(session, user.business_id, Reason.INTAKE_RESUMED)
    return state


@router.get("/users", response_model=list[OperatorUserOut], responses=OWNER)
async def list_users(user: OwnerOnly, session: DbSession):
    rows = await operator_service.list_users(session, user.business_id)
    return [OperatorUserOut.model_validate(r, from_attributes=True) for r in rows]


@router.post(
    "/users",
    response_model=OperatorUserOut,
    status_code=201,
    responses={**OWNER, 409: {"model": ErrorResponse}},
)
async def create_operator(body: CreateOperatorRequest, user: OwnerOnly, session: DbSession):
    """El dueño da de alta a una persona de su equipo (rol operator)."""
    created = await auth_service.create_operator(
        session, business_id=user.business_id, email=body.email, password=body.password
    )
    await session.commit()
    return OperatorUserOut(id=created.id, email=created.email, role=created.role, is_active=True)