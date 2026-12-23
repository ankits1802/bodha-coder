from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from app.ai.contracts import ModelReply
from app.ai.file_fields import requested_file

__all__ = ["FakeFileModel"]


@dataclass
class FakeFileModel:
    answers: dict[str, dict[str, Any] | str | Exception] = field(default_factory=dict)
    asked: list[dict[str, Any]] = field(default_factory=list)
    model: str = "fake-gemini"

    async def generate(
        self,
        prompt: str,
        *,
        schema: dict[str, Any] | None,
        pdf: bytes | None = None,
        system: str | None = None,
    ) -> ModelReply:
        file = requested_file(prompt)
        self.asked.append(file)
        answer = self.answers.get(file["fileName"], {})
        if isinstance(answer, Exception):
            raise answer
        text = answer if isinstance(answer, str) else json.dumps({"notes": "one", **answer})
        return ModelReply(text=text, model=self.model, input_tokens=3000, output_tokens=300)

    async def aclose(self) -> None:
        return None

    @property
    def names(self) -> list[str]:
        return [file["fileName"] for file in self.asked]
