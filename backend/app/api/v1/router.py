from fastapi import APIRouter

from app.api.v1 import (
    auth,
    health,
    operator_business,
    operator_queue,
    operator_services,
    operator_stations,
    operator_tickets,
    public,
)

api_router = APIRouter()
api_router.include_router(health.router, tags=["health"])
api_router.include_router(public.router)
api_router.include_router(auth.router)
api_router.include_router(operator_business.router)
api_router.include_router(operator_services.router)
api_router.include_router(operator_stations.router)
api_router.include_router(operator_queue.router)
api_router.include_router(operator_tickets.router)