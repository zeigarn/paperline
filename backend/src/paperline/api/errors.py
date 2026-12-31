"""Error responses in the format of RFC 9457 (application/problem+json)."""

import logging
from collections.abc import Mapping
from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.exc import DataError
from starlette.exceptions import HTTPException

from paperline.logs import request_id

logger = logging.getLogger(__name__)


class Problem(BaseModel):
    """Every error response has this shape. `code` is stable, `title` is for people."""

    type: str = "about:blank"
    title: str
    status: int
    code: str
    request_id: str | None = None
    issues: list[dict[str, object]] | None = None


class ApiError(Exception):
    def __init__(
        self,
        status: int,
        code: str,
        title: str,
        *,
        issues: list[dict[str, object]] | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> None:
        super().__init__(title)
        self.problem = Problem(title=title, status=status, code=code, issues=issues)
        self.headers = headers


def not_found(what: str) -> ApiError:
    return ApiError(404, "NOT_FOUND", f"{what} does not exist.")


def _respond(problem: Problem, headers: Mapping[str, str] | None = None) -> JSONResponse:
    problem.request_id = request_id.get()
    return JSONResponse(
        problem.model_dump(exclude_none=True),
        status_code=problem.status,
        media_type="application/problem+json",
        headers=dict(headers or {}),
    )


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    def api_error(_: Request, error: ApiError) -> JSONResponse:
        return _respond(error.problem, error.headers)

    @app.exception_handler(RequestValidationError)
    def invalid_request(_: Request, error: RequestValidationError) -> JSONResponse:
        # The rejected value is left out on purpose: it can be a password.
        issues: list[dict[str, object]] = [
            {"path": [str(part) for part in item["loc"]], "message": item["msg"]}
            for item in error.errors()
        ]
        return _respond(
            Problem(
                title="The request is not valid.", status=422, code="INVALID_REQUEST", issues=issues
            )
        )

    @app.exception_handler(HTTPException)
    def http_error(_: Request, error: HTTPException) -> JSONResponse:
        name = HTTPStatus(error.status_code).name
        return _respond(
            Problem(title=str(error.detail), status=error.status_code, code=name), error.headers
        )

    @app.exception_handler(DataError)
    def not_storable(_: Request, error: DataError) -> JSONResponse:
        # For example text with a NUL character: a problem of the request, not of the server.
        logger.warning("data_refused_by_database", extra={"reason": type(error.orig).__name__})
        return _respond(
            Problem(title="A value cannot be stored.", status=422, code="INVALID_REQUEST")
        )

    @app.exception_handler(Exception)
    def unexpected(_: Request, error: Exception) -> JSONResponse:
        logger.error("unexpected_error", exc_info=error)
        return _respond(
            Problem(title="An unexpected error occurred.", status=500, code="INTERNAL_ERROR")
        )
