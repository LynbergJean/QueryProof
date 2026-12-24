import logging
import traceback

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from psycopg import OperationalError
from starlette.exceptions import HTTPException

from .logs import request_id

logger = logging.getLogger(__name__)


class AppError(Exception):
    status = 500
    code = "error"

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class BadRequest(AppError):
    status, code = 400, "bad_request"


class Unauthorized(AppError):
    status, code = 401, "unauthorized"


class Forbidden(AppError):
    status, code = 403, "forbidden"


class NotFound(AppError):
    status, code = 404, "not_found"


class Conflict(AppError):
    status, code = 409, "conflict"


class TooManyRequests(AppError):
    status, code = 429, "too_many_requests"


def error_reply(status: int, code: str, message: str, headers=None) -> JSONResponse:
    body = {"error": {"code": code, "message": message}, "request_id": request_id.get()}
    return JSONResponse(body, status, headers=headers)


async def on_app_error(_: Request, error: AppError) -> JSONResponse:
    logger.info("%s: %s", error.code, error.message)
    headers = {"WWW-Authenticate": "Bearer"} if error.status == 401 else None
    return error_reply(error.status, error.code, error.message, headers)


async def on_invalid_input(_: Request, error: RequestValidationError) -> JSONResponse:
    problems = [
        f"{'.'.join(map(str, problem['loc']))}: {problem['msg']}" for problem in error.errors()
    ]
    return error_reply(422, "invalid_input", "; ".join(problems))


async def on_http_error(_: Request, error: HTTPException) -> JSONResponse:
    code = str(error.detail).lower().replace(" ", "_")
    return error_reply(error.status_code, code, str(error.detail), error.headers)


async def on_database_down(_: Request, error: OperationalError) -> JSONResponse:
    logger.error("The app database did not answer: %s", error)
    return error_reply(503, "unavailable", "The app's database is not available. Try again soon.")


async def on_unwritten(_: Request, error: NotImplementedError) -> JSONResponse:
    frame = list(traceback.walk_tb(error.__traceback__))[-1][0]
    name = frame.f_code.co_qualname
    logger.warning("%s is not written yet", name)
    return error_reply(501, "not_written", f"{name} is not written yet.")


def add_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, on_app_error)
    app.add_exception_handler(RequestValidationError, on_invalid_input)
    app.add_exception_handler(HTTPException, on_http_error)
    app.add_exception_handler(OperationalError, on_database_down)
    app.add_exception_handler(NotImplementedError, on_unwritten)
