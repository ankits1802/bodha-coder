from __future__ import annotations

from collections.abc import Sequence

from app.ai.bundle import bundle_schema
from app.ai.contracts import ModelClient, ModelReply, ModelRequest, ReviewInputs
from app.ai.parts import Part
from app.ai.prompts.context import SYSTEM_INSTRUCTION
from app.ai.prompts.frame import render_review_prompt
from app.ai.rule_questions import audit_answer_type

__all__ = ["Call", "ask_for", "request_for"]

Call = tuple[ModelRequest, ModelReply]


def request_for(inputs: ReviewInputs, parts: Sequence[Part]) -> ModelRequest:
    schema = bundle_schema(parts, audit=audit_answer_type(inputs))
    return ModelRequest(render_review_prompt(inputs, parts), schema, SYSTEM_INSTRUCTION)


async def ask_for(client: ModelClient, inputs: ReviewInputs, parts: Sequence[Part]) -> Call:
    request = request_for(inputs, parts)
    reply = await client.generate(request.prompt, schema=request.schema, pdf=inputs.pdf or None, system=request.system)
    return request, reply
