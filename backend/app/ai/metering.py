from __future__ import annotations

from typing import Any

from app.ai.contracts import ModelClient, ModelReply
from app.ai.errors import ModelError

__all__ = ["MeteredClient"]


class MeteredClient:
    def __init__(self, client: ModelClient) -> None:
        self._client = client
        self.spent: list[ModelReply] = []

    async def generate(
        self,
        prompt: str,
        *,
        schema: dict[str, Any] | None,
        pdf: bytes | None = None,
        system: str | None = None,
    ) -> ModelReply:
        try:
            reply = await self._client.generate(prompt, schema=schema, pdf=pdf, system=system)
        except ModelError as error:
            self.spent.extend(error.spent)
            raise
        self.spent.append(reply)
        return reply
