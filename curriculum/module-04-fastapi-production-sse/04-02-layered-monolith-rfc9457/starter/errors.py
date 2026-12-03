from __future__ import annotations

from fastapi import FastAPI


class DomainProblemError(Exception):
    status_code: int = 400
    error_type: str = "urn:problem:bad-request"
    title: str = "Bad Request"

    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


class NotFoundError(DomainProblemError):
    status_code = 404
    error_type = "urn:problem:not-found"
    title = "Resource Not Found"


class ConflictError(DomainProblemError):
    status_code = 409
    error_type = "urn:problem:conflict"
    title = "Conflict"


class ForbiddenError(DomainProblemError):
    status_code = 403
    error_type = "urn:problem:forbidden"
    title = "Forbidden"


def register_problem_handlers(app: FastAPI) -> None:
    """Register RFC 9457 application/problem+json handlers on app."""
    raise NotImplementedError("TODO: register DomainProblemError and RequestValidationError handlers")
