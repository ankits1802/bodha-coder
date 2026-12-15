from __future__ import annotations

import asyncio
from typing import Any

import pytest

from app.adapters.image_models import BoundedImageModel
from app.ai.contracts import ModelReply
from app.ai.errors import ModelUnavailable

REPLY = ModelReply(text='{"is_signature": true}', model="gemini-test-001", input_tokens=10, output_tokens=5)


class SlowImageModel:
    def __init__(self, seconds: float) -> None:
        self.seconds = seconds
        self.closed = False

    async def inspect_image(self, prompt: str, *, schema: dict[str, Any], image: bytes, mime_type: str) -> ModelReply:
        await asyncio.sleep(self.seconds)
        return REPLY

    async def aclose(self) -> None:
        self.closed = True


async def test_an_image_check_that_answers_in_time_returns_its_reply() -> None:
    model = BoundedImageModel(SlowImageModel(0), seconds=1)

    reply = await model.inspect_image("is this a signature", schema={}, image=b"\x89PNG", mime_type="image/png")

    assert reply == REPLY


async def test_an_image_check_past_its_bound_is_unavailable_and_stops_waiting() -> None:
    model = BoundedImageModel(SlowImageModel(10), seconds=0.01)

    with pytest.raises(ModelUnavailable, match=r"^The image check took longer than 0.01 s\.$"):
        await asyncio.wait_for(
            model.inspect_image("is this a signature", schema={}, image=b"\x89PNG", mime_type="image/png"), 2
        )


async def test_closing_the_bounded_model_closes_the_model_it_wraps() -> None:
    inner = SlowImageModel(0)

    await BoundedImageModel(inner, seconds=1).aclose()

    assert inner.closed
