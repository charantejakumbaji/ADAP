"""Return safe, consistent messages. Never serialize exception inputs or SQL."""
import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException

logger = logging.getLogger("adap")


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str, fields: dict | None = None):
        super().__init__(code)
        self.status = status
        self.code = code
        self.message = message
        self.fields = fields


def error_response(error: ApiError) -> JSONResponse:
    body = {"code": error.code, "message": error.message}
    if error.fields:
        body["fields"] = error.fields
    return JSONResponse({"error": body}, status_code=error.status, headers={"Cache-Control": "no-store"})


def register_errors(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def known_error(_: Request, exc: ApiError):
        return error_response(exc)

    @app.exception_handler(RequestValidationError)
    async def invalid_input(_: Request, exc: RequestValidationError):
        fields = {}
        for item in exc.errors():
            loc = item["loc"]
            if item["type"] == "extra_forbidden" or len(loc) < 2:
                fields["request"] = "Check the submitted fields."
            else:
                # Never return arbitrary input, validation context or a password.
                fields[str(loc[1])] = item["msg"].removeprefix("Value error, ")
        return error_response(ApiError(422, "INVALID_INPUT", "Check the highlighted fields.", fields))

    @app.exception_handler(HTTPException)
    async def http_error(_: Request, exc: HTTPException):
        return error_response(ApiError(exc.status_code, "HTTP_ERROR", "Request unavailable."))

    @app.exception_handler(SQLAlchemyError)
    async def database_error(_: Request, exc: SQLAlchemyError):
        logger.warning("Database request failed (%s)", type(exc).__name__)
        return error_response(ApiError(503, "DATABASE_UNAVAILABLE", "Database unavailable. Try again shortly."))
