from fastapi import FastAPI

from app.api.error_handlers import register_error_handlers
from app.api.v1.router import api_router

app = FastAPI(title="TurnFlow API", version="0.1.0")
register_error_handlers(app)
app.include_router(api_router, prefix="/api/v1")
