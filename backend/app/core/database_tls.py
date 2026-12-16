from __future__ import annotations

import ssl

from app.core.config import Settings


def tls_connect_args(settings: Settings) -> dict[str, ssl.SSLContext]:
    if not settings.database_ca_file:
        return {}
    return {"ssl": ssl.create_default_context(cafile=settings.database_ca_file)}
