from datetime import date, datetime
from zoneinfo import ZoneInfo


def local_today(tz_name: str) -> date:
    """Fecha de hoy en la zona horaria del negocio (el "día de servicio" de los turnos)."""
    return datetime.now(ZoneInfo(tz_name)).date()
