"""API key authentication for protected endpoints."""

import hmac

from fastapi import HTTPException, Security
from fastapi.security import APIKeyHeader

from app.config import settings

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def verify_api_key(api_key: str | None = Security(api_key_header)) -> str:
    """Validate the supplied API key using a constant-time comparison."""
    configured_key = settings.agent_api_key
    if (
        not configured_key
        or api_key is None
        or not hmac.compare_digest(api_key, configured_key)
    ):
        raise HTTPException(status_code=401, detail="Invalid or missing API key")
    return api_key
