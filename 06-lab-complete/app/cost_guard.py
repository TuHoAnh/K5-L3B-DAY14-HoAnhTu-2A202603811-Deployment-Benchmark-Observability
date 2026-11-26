"""Daily and monthly LLM cost accounting backed by Redis."""

import logging
import threading
from datetime import datetime, timezone

from fastapi import HTTPException
from redis.exceptions import RedisError

from app.config import settings
from app.redis_client import r

logger = logging.getLogger(__name__)
PRICE_INPUT_PER_1K = 0.00015
PRICE_OUTPUT_PER_1K = 0.0006
DAILY_TTL_SECONDS = 172800
MONTHLY_TTL_SECONDS = 2764800

_memory_daily: dict[str, float] = {}
_memory_monthly: dict[str, float] = {}
_memory_lock = threading.Lock()
_warning_lock = threading.Lock()
_fallback_warning_logged = False


def _periods() -> tuple[str, str]:
    now = datetime.now(timezone.utc)
    return now.strftime("%Y-%m-%d"), now.strftime("%Y-%m")


def _warn_fallback() -> None:
    global _fallback_warning_logged
    with _warning_lock:
        if not _fallback_warning_logged:
            logger.warning("Cost guard using in-memory fallback because Redis is unavailable")
            _fallback_warning_logged = True


def _read_memory_totals(daily_key: str, monthly_key: str) -> tuple[float, float]:
    with _memory_lock:
        return _memory_daily.get(daily_key, 0.0), _memory_monthly.get(monthly_key, 0.0)


def check_budget() -> None:
    """Reject requests when either configured spending period is exhausted."""
    day, month = _periods()
    daily_key = f"cost:daily:{day}"
    monthly_key = f"cost:monthly:{month}"

    if r is None:
        _warn_fallback()
        daily_spent, monthly_spent = _read_memory_totals(daily_key, monthly_key)
    else:
        try:
            daily_spent = float(r.get(daily_key) or 0.0)
            monthly_spent = float(r.get(monthly_key) or 0.0)
        except RedisError:
            _warn_fallback()
            daily_spent, monthly_spent = _read_memory_totals(daily_key, monthly_key)

    if daily_spent >= settings.daily_budget_usd or monthly_spent >= settings.monthly_budget_usd:
        raise HTTPException(status_code=402, detail="Budget exceeded")


def record_cost(input_tokens: int, output_tokens: int) -> float:
    """Calculate a request's USD cost and add it to daily/monthly totals."""
    cost = (
        (input_tokens / 1000.0) * PRICE_INPUT_PER_1K
        + (output_tokens / 1000.0) * PRICE_OUTPUT_PER_1K
    )
    day, month = _periods()
    daily_key = f"cost:daily:{day}"
    monthly_key = f"cost:monthly:{month}"

    if r is None:
        _warn_fallback()
        with _memory_lock:
            _memory_daily[daily_key] = _memory_daily.get(daily_key, 0.0) + cost
            _memory_monthly[monthly_key] = _memory_monthly.get(monthly_key, 0.0) + cost
        return cost

    try:
        pipeline = r.pipeline(transaction=True)
        pipeline.incrbyfloat(daily_key, cost)
        pipeline.expire(daily_key, DAILY_TTL_SECONDS)
        pipeline.incrbyfloat(monthly_key, cost)
        pipeline.expire(monthly_key, MONTHLY_TTL_SECONDS)
        pipeline.execute()
    except RedisError:
        _warn_fallback()
        with _memory_lock:
            _memory_daily[daily_key] = _memory_daily.get(daily_key, 0.0) + cost
            _memory_monthly[monthly_key] = _memory_monthly.get(monthly_key, 0.0) + cost
    return cost
