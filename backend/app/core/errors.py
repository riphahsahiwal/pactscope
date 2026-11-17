"""Stable API error codes and the error envelope (API.md section 4).

Error responses never include stack traces, SQL, secrets, internal file
paths, tokens, or contract excerpts. Cross-tenant lookups return 404, not
403, so a caller cannot learn whether another tenant's resource exists.
"""

from fastapi import Request
from fastapi.responses import JSONResponse


class ApiError(Exception):
    """An error that maps to a stable API error code."""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        details: dict | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details or {}


def unauthenticated(message: str = "Authentication is required.") -> ApiError:
    """401 — no usable credentials were supplied."""
    return ApiError(401, "UNAUTHENTICATED", message)


def forbidden(message: str = "Access is not allowed.") -> ApiError:
    """403 — the caller is authenticated but not permitted."""
    return ApiError(403, "FORBIDDEN", message)


def not_found(message: str = "The requested resource was not found.") -> ApiError:
    """404 — also used for cross-tenant lookups (no existence leak)."""
    return ApiError(404, "RESOURCE_NOT_FOUND", message)


def error_response(request: Request, status_code: int, code: str, message: str) -> JSONResponse:
    """Build the standard error envelope for a request."""
    request_id = getattr(request.state, "request_id", "req_unknown")
    return JSONResponse(
        status_code=status_code,
        content={
            "error": {
                "code": code,
                "message": message,
                "details": {},
                "request_id": request_id,
            }
        },
    )


async def api_error_handler(request: Request, exc: Exception) -> JSONResponse:
    """Handle ApiError with the standard envelope.

    The parameter is typed as Exception because Starlette's
    ``add_exception_handler`` requires that signature; the handler is
    only registered for ApiError, so the cast is safe.
    """
    assert isinstance(exc, ApiError)
    return error_response(request, exc.status_code, exc.code, exc.message)


async def starlette_http_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Handle Starlette HTTP exceptions (unknown routes, bad methods, bad
    validation) with the standard envelope instead of the default body."""
    from starlette.exceptions import HTTPException

    status_code = exc.status_code if isinstance(exc, HTTPException) else 500
    code = {
        404: "RESOURCE_NOT_FOUND",
        405: "METHOD_NOT_ALLOWED",
        422: "VALIDATION_ERROR",
    }.get(status_code, "INTERNAL_ERROR")
    message = {
        404: "The requested resource was not found.",
        405: "The method is not allowed for this resource.",
        422: "The request could not be validated.",
    }.get(status_code, "An unexpected error occurred.")
    return error_response(request, status_code, code, message)


async def unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
    """Handle unexpected errors without leaking internals."""
    return error_response(request, 500, "INTERNAL_ERROR", "An unexpected error occurred.")
