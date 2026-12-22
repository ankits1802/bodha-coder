from __future__ import annotations

CODE_BY_STATUS = {
    400: "bad_request",
    401: "unauthorized",
    403: "forbidden",
    404: "not_found",
    405: "method_not_allowed",
    409: "conflict",
    422: "invalid",
    429: "rate_limited",
    500: "server_error",
    503: "unavailable",
}
CODE_STATUS_EXTRAS = {
    "drive_account_in_use": 409,
    "drive_consent_again": 409,
    "drive_not_connected": 409,
    "estimate_changed": 409,
    "own_sign_in_required": 403,
    "password_saved": 403,
    "plan_ended": 403,
    "project_closed": 409,
    "sign_in_again": 403,
    "signature_required": 409,
    "sso_required": 403,
}
ERROR_CODES = (*CODE_BY_STATUS.values(), *CODE_STATUS_EXTRAS)
SERVER_ERROR_MESSAGE = "something went wrong on our side; try again"


class AppError(Exception):
    status_code = 400
    code = "bad_request"

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class Unauthorized(AppError):
    status_code = 401
    code = "unauthorized"


class Forbidden(AppError):
    status_code = 403
    code = "forbidden"


class NotFound(AppError):
    status_code = 404
    code = "not_found"


class Conflict(AppError):
    status_code = 409
    code = "conflict"


class OwnSignInRequired(Forbidden):
    code = "own_sign_in_required"


class SignatureRequired(Conflict):
    code = "signature_required"


class ProjectClosed(Conflict):
    code = "project_closed"


class EstimateChanged(Conflict):
    code = "estimate_changed"


class DriveNotConnected(Conflict):
    code = "drive_not_connected"


class DriveConsentAgain(Conflict):
    code = "drive_consent_again"


class DriveAccountInUse(Conflict):
    code = "drive_account_in_use"


class Invalid(AppError):
    status_code = 422
    code = "invalid"


class Unavailable(AppError):
    status_code = 503
    code = "unavailable"


class RateLimited(AppError):
    status_code = 429
    code = "rate_limited"

    def __init__(self, minutes: int) -> None:
        unit = "minute" if minutes == 1 else "minutes"
        super().__init__(f"Too many attempts. Try again in {minutes} {unit}.")
        self.minutes = minutes
