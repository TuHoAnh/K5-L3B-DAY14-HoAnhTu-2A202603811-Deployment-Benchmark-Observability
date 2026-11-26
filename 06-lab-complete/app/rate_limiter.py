"""Redis-backed sliding-window rate limiting with a local fallback."""

import logging
import math
import threading
import time
import uuid
from collections import defaultdict, deque

from fastapi import HTTPException
from redis.exceptions import RedisError

from app.config import settings
from app.redis_client import r

logger = logging.getLogger(__name__)
WINDOW_SECONDS = 60
REDIS_TTL_SECONDS = 65

_memory_windows: dict[str, deque[float]] = defaultdict(deque)
_memory_lock = threading.Lock()
_warning_lock = threading.Lock()
_fallback_warning_logged = False


def _warn_fallback() -> None:
    global _fallback_warning_logged
    with _warning_lock:
        if not _fallback_warning_logged:
            logger.warning("Rate limiter using in-memory fallback because Redis is unavailable")
            _fallback_warning_logged = True


def _check_memory_window(key: str, now: float) -> None:
    """Apply the same 60-second sliding window for local development."""
    limit = settings.rate_limit_per_minute
    with _memory_lock:
        window = _memory_windows[key]
        cutoff = now - WINDOW_SECONDS
        while window and window[0] <= cutoff:
            window.popleft()

        if len(window) >= limit:
            retry_after = max(1, math.ceil(window[0] + WINDOW_SECONDS - now))
            raise HTTPException(
                status_code=429,
                detail="Rate limit exceeded",
                headers={"Retry-After": str(retry_after)},
            )
        window.append(now)


def check_rate_limit(key: str) -> None:
    """Allow up to the configured number of requests per key in 60 seconds."""
    now = time.time()
    redis_key = f"ratelimit:{key}"
    limit = settings.rate_limit_per_minute

    if r is None:
        _warn_fallback()
        _check_memory_window(key, now)
        return

    try:
        r.zremrangebyscore(redis_key, 0, now - WINDOW_SECONDS)
        count = r.zcard(redis_key)
        if count >= limit:
            oldest = r.zrange(redis_key, 0, 0, withscores=True)
            oldest_score = oldest[0][1] if oldest else now
            retry_after = max(1, math.ceil(oldest_score + WINDOW_SECONDS - now))
            raise HTTPException(
                status_code=429,
                detail="Rate limit exceeded",
                headers={"Retry-After": str(retry_after)},
            )

        pipeline = r.pipeline()
        pipeline.zadd(redis_key, {f"{now}:{uuid.uuid4().hex[:8]}": now})
        pipeline.expire(redis_key, REDIS_TTL_SECONDS)
        pipeline.execute()
    except HTTPException:
        raise
    except RedisError:
        _warn_fallback()
        _check_memory_window(key, now)
