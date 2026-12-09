from fastapi import FastAPI

from app.api.error_handlers import register_error_handlers
from app.api.v1.router import api_router
from app.core.config import get_settings

# En producción aborta el arranque si la configuración es insegura (clave de ejemplo, etc.).
get_settings().check_production_safety()

app = FastAPI(title="TurnFlow API", version="0.1.0")
register_error_handlers(app)
app.include_router(api_router, prefix="/api/v1")