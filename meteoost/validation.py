"""Hard validation rules for initial data and model state metadata."""
from __future__ import annotations
from datetime import datetime


def require_initial_step(start_step: int, end_step: int, forecast_time: int) -> None:
    """Reject every GRIB product that is not exactly the initialized state."""
    if (start_step, end_step, forecast_time) != (0, 0, 0):
        raise ValueError(
            "Nur ICON-Startwerte sind erlaubt: erwartet werden startStep=0, "
            "endStep=0 und forecastTime=0."
        )


def require_same_reference_time(actual: datetime, expected: datetime) -> None:
    if actual != expected:
        raise ValueError(f"Mischung verschiedener Modellläufe nicht erlaubt: {actual} != {expected}.")
