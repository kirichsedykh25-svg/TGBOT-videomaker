"""Оценка для индикатора. Не меняет измеренный прогресс задачи."""

from __future__ import annotations

from typing import Any


def progress_motion(data: dict[str, Any], now: float) -> dict[str, float] | None:
    """Параметры движения до следующей контрольной точки, без часов клиента."""
    if not data.get("progress_at") or not data.get("steps") or not data.get("step"):
        return None
    start = data.get("progress_from", data.get("progress", 0.0))
    # Оставляем зазор в одну десятую процента до подтверждения следующего шага.
    end = data["step"] / data["steps"] - 0.001
    if start >= end:
        return None
    measured = data.get("stage_progress") is not None
    # Если первый замер после паузы отстаёт от показанной оценки, не ждём
    # заново три секунды при каждом замере: полоса всё ещё движется.
    delay = 3 if measured and start <= data["progress"] else 0
    return {
        "start": start, "end": end,
        "age": now - data["progress_at"] - delay,
        "scale": 180 if measured else 45,
    }


def display_progress(data: dict[str, Any], now: float) -> float:
    motion = progress_motion(data, now)
    if not motion:
        return float(data.get("progress") or 0)
    age = max(0.0, motion["age"])
    return motion["start"] + (motion["end"] - motion["start"]) * age / (age + motion["scale"])
