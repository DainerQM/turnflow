"""Estimación del tiempo de espera. Python puro, sin base de datos."""

import math
from collections.abc import Sequence


def estimate_wait_minutes(durations_ahead: Sequence[int], active_stations: int) -> int:
    """Minutos estimados = suma de lo que dura cada turno por delante / puestos activos.

    Un local sin puestos activos se trata como uno solo, para no dividir por cero.
    """
    if not durations_ahead:
        return 0
    return math.ceil(sum(durations_ahead) / max(active_stations, 1))
