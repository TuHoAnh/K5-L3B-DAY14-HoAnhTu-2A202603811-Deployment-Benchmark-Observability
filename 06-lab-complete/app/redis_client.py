"""Redis client dùng chung cho các thành phần stateful."""

import logging

import redis

from app.config import settings

logger = logging.getLogger(__name__)

r = None
if settings.redis_url:
    try:
        r = redis.from_url(
            settings.redis_url,
            decode_responses=True,
            socket_connect_timeout=1.5,
            socket_timeout=1.5,
        )
    except Exception:
        logger.warning("Redis client configuration failed; using local fallback")
        r = None


def redis_healthy() -> bool:
    """Return whether Redis responds to a ping without blocking app startup."""
    if r is None:
        return False
    try:
        return bool(r.ping())
    except Exception:
        return False


def close_redis() -> None:
    """Close the Redis connection pool during application shutdown."""
    if r is None:
        return
    try:
        r.close()
    except Exception:
        logger.warning("Redis client close failed")
