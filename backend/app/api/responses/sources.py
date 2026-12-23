from __future__ import annotations

from typing import Literal

from app.api.responses.base import View
from app.models.source_files import PART_OUTCOMES, SOURCE_STATES
from app.models.upload_runs import RUN_CHANNELS
from app.services.source_boundaries import BoundaryProblem

__all__ = ["NoteSourceView", "ProposedNoteView", "SourceDetail", "SourcePartView", "SourceRow"]


class NoteSourceView(View):
    id: str
    pages: list[int]


class SourceRow(View):
    id: str
    file_name: str
    channel: Literal[RUN_CHANNELS]
    project_id: str | None
    pages: int
    state: Literal[SOURCE_STATES]
    error: str | None
    created_at: str
    notes: int


class ProposedNoteView(View):
    pages: list[int]
    patient: str | None
    birth_date: str | None
    service_date: str | None
    provider: str | None
    problems: list[BoundaryProblem]


class SourcePartView(View):
    id: str
    name: str
    pages: list[int]
    outcome: Literal[PART_OUTCOMES] | None
    note_id: str | None


class SourceDetail(SourceRow):
    revision: int
    proposed: list[ProposedNoteView]
    left_out: list[int]
    chosen: list[list[int]]
    parts: list[SourcePartView]
