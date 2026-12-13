from __future__ import annotations


class AppError(Exception):
    """Base domain exception mapped to structured HTTP error responses."""

    status_code: int = 500
    default_code: str = "internal_error"
    default_message: str = "An unexpected error occurred."

    def __init__(
        self,
        message: str | None = None,
        code: str | None = None,
        status_code: int | None = None,
    ) -> None:
        resolved_message = message if message is not None else self.default_message
        super().__init__(resolved_message)
        self.message = resolved_message
        self.code = code if code is not None else self.default_code
        if status_code is not None:
            self.status_code = status_code


class BadRequestError(AppError):
    status_code = 400
    default_code = "bad_request"
    default_message = "Invalid request."


class UnauthorizedError(AppError):
    status_code = 401
    default_code = "unauthorized"
    default_message = "Authentication required."


class ForbiddenError(AppError):
    status_code = 403
    default_code = "forbidden"
    default_message = "You do not have permission to perform this action."


class NotFoundError(AppError):
    status_code = 404
    default_code = "not_found"
    default_message = "Requested resource was not found."


class ConflictError(AppError):
    status_code = 409
    default_code = "conflict"
    default_message = "Resource conflict."


class PoolExhaustedError(AppError):
    status_code = 410
    default_code = "pool_exhausted"
    default_message = "All active vouchers have been claimed."
