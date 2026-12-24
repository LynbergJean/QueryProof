import logging
import time
import uuid

from fastapi import FastAPI, Request

from .errors import error_reply
from .logs import request_id

logger = logging.getLogger(__name__)


async def track_request(request: Request, call_next):
    request_id.set(uuid.uuid4().hex[:8])
    started = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        logger.exception("%s %s crashed", request.method, request.url.path)
        response = error_reply(500, "internal_error", "Something went wrong on our side.")
    milliseconds = (time.perf_counter() - started) * 1000
    logger.info(
        "%s %s %s in %.0f ms",
        request.method,
        request.url.path,
        response.status_code,
        milliseconds,
    )
    response.headers["X-Request-ID"] = request_id.get()
    return response


def add_request_tracking(app: FastAPI) -> None:
    app.middleware("http")(track_request)
