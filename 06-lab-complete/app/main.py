"""Production-ready FastAPI app for the Day 14 final project."""

import asyncio
import json
import logging
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.auth import verify_api_key
from app.config import settings
from app.cost_guard import check_budget, record_cost
from app.rate_limiter import check_rate_limit
from app.redis_client import close_redis, redis_healthy
from utils.mock_llm import ask as llm_ask


class JSONFormatter(logging.Formatter):
    """Format each log record as one JSON object without exposing exceptions."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "lvl": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        for key in ("event", "method", "path", "status", "ms"):
            if hasattr(record, key):
                payload[key] = getattr(record, key)
        return json.dumps(payload, ensure_ascii=False)


_handler = logging.StreamHandler()
_handler.setFormatter(JSONFormatter())
_root_logger = logging.getLogger()
_root_logger.handlers.clear()
_root_logger.addHandler(_handler)
_root_logger.setLevel(getattr(logging, settings.log_level.upper(), logging.INFO))
logger = logging.getLogger("app")

_is_ready = False
_in_flight = 0
_started_at = time.time()


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _is_ready
    _is_ready = True
    logger.info("Application startup", extra={"event": "startup"})
    try:
        yield
    finally:
        _is_ready = False
        logger.info("Application shutdown", extra={"event": "shutdown"})
        deadline = time.monotonic() + 5.0
        while _in_flight > 0 and time.monotonic() < deadline:
            await asyncio.sleep(0.1)
        close_redis()


app = FastAPI(title="Production AI Agent", lifespan=lifespan)


class AskRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)
    user_id: str | None = None


@app.middleware("http")
async def track_requests(request: Request, call_next):
    global _in_flight
    _in_flight += 1
    started = time.perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        return response
    finally:
        _in_flight -= 1
        elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
        logger.info(
            "Request completed",
            extra={
                "event": "request",
                "method": request.method,
                "path": request.url.path,
                "status": status,
                "ms": elapsed_ms,
            },
        )


@app.exception_handler(Exception)
async def internal_error_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.error(
        "Unhandled application error",
        extra={"event": "internal_error", "path": request.url.path},
    )
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


@app.get("/health")
def health():
    """Liveness endpoint stays available while Redis is down."""
    return {
        "status": "ok",
        "uptime_seconds": round(time.time() - _started_at, 1),
        "environment": settings.environment,
    }


@app.get("/ready")
def ready():
    """Readiness endpoint excludes the app until startup and Redis are healthy."""
    if not _is_ready or not redis_healthy():
        raise HTTPException(status_code=503, detail="Service not ready")
    return {"ready": True}


@app.post("/ask")
def ask(
    body: AskRequest,
    api_key: str = Depends(verify_api_key),
):
    check_rate_limit(api_key)
    check_budget()
    answer = llm_ask(body.question)
    input_tokens = max(1, len(body.question.split()) * 2)
    output_tokens = max(1, len(answer.split()) * 2)
    record_cost(input_tokens, output_tokens)
    return {"question": body.question, "answer": answer, "user_id": body.user_id}
