from __future__ import annotations

import asyncio
from dataclasses import replace

import pytest

from app.ai.contracts import ModelReply, PdfLayer
from app.ai.errors import ModelRateLimited
from app.ai.transcription import transcribed
from tests.ai.answers import PDF, review_inputs


class FirstGroupRefused:
    def __init__(self) -> None:
        self.started = 0
        self.finished = 0

    async def generate(self, prompt, *, schema, pdf=None, system=None) -> ModelReply:
        self.started += 1
        if self.started == 1:
            await asyncio.sleep(0)
            raise ModelRateLimited("the quota is used up")
        await asyncio.sleep(0.05)
        self.finished += 1
        return ModelReply(text='{"extracted_text": "Seen."}', model="fake", input_tokens=1, output_tokens=1)


async def test_a_failed_page_group_stops_the_others_and_keeps_its_own_error() -> None:
    client = FirstGroupRefused()
    pages = tuple(range(1, 121))
    inputs = replace(review_inputs(note_text=None, pdf=PDF), pdf_layer=PdfLayer(("",) * 120, pages))

    with pytest.raises(ModelRateLimited):
        await transcribed(client, inputs)
    await asyncio.sleep(0.2)

    assert (client.started < 12, client.finished) == (True, 0)


class SecondGroupUnreadable:
    async def generate(self, prompt, *, schema, pdf=None, system=None) -> ModelReply:
        unreadable = "[Page 11]" in prompt
        text = "not an answer" if unreadable else '{"extracted_text": "Seen."}'
        return ModelReply(text=text, model="fake", input_tokens=1, output_tokens=1)


async def test_the_pages_no_answer_could_be_read_for_are_named() -> None:
    inputs = replace(review_inputs(note_text=None, pdf=PDF), pdf_layer=PdfLayer(("",) * 25, tuple(range(1, 26))))

    result = await transcribed(SecondGroupUnreadable(), inputs)

    assert result.pages_not_read == tuple(range(11, 21))
    assert result.text is not None and result.text.count("Seen.") == 2
