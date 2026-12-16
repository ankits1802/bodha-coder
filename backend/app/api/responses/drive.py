from app.api.responses.base import View

__all__ = ["DriveAccessView", "DriveConnectionView"]


class DriveConnectionView(View):
    connected: bool
    email: str | None


class DriveAccessView(View):
    access_token: str
    expires_in: int
