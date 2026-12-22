from typing import Literal

from app.api.responses.base import NoteStatus, View
from app.services.batch_voids import BATCH_REFUSALS

__all__ = [
    "BatchPage",
    "BatchVoidPreview",
    "FilePreview",
    "MatchConfidence",
    "PickerConfig",
    "PickerSetup",
    "PreviewSameVisit",
    "RefusedNote",
    "UploadLimits",
    "UploadResult",
    "UploadedBatch",
    "VoidedBatch",
]

PlacementField = Literal["provider", "service_date", "place"]


class MatchConfidence(View):
    provider: float
    service_date: float
    place: float
    patient: float


class PreviewSameVisit(View):
    note_id: str | None
    provider_id: str
    service_date: str
    file_name: str | None


class FilePreview(View):
    file_name: str
    cpt: str | None
    note_code: str | None
    duplicate: bool
    same_visits: list[PreviewSameVisit]
    provider_id: str | None
    service_date: str | None
    code_set_gap: str | None
    place_code: str | None
    patient_name: str | None
    confidence: MatchConfidence
    overall: float
    to_check: list[PlacementField]
    place_read: bool
    needs_split: bool
    payer_id: str | None
    payer_confidence: float
    payer_confident: bool


class PickerConfig(View):
    client_id: str
    api_key: str
    app_id: str


class PickerSetup(View):
    picker: PickerConfig | None


class UploadLimits(View):
    max_file_mb: int
    code_sets_from: str
    code_sets_through: str
    visit_rules_from: str


class UploadResult(View):
    batch_id: str | None
    batch_ids: list[str]
    run_id: str | None
    accepted: list[str]
    duplicates: list[str]
    same_visits: list[str]
    outside_codes: list[str]


class UploadedBatch(View):
    id: str
    run_id: str | None
    project_id: str | None
    provider_name: str
    service_date: str
    place_code: str
    visit_type: str
    uploaded_by: str
    created_at: str
    counts: dict[NoteStatus, int]


class BatchPage(View):
    items: list[UploadedBatch]
    total: int
    offset: int
    page_size: int


class RefusedNote(View):
    note_id: str
    reason: Literal[BATCH_REFUSALS]


class VoidedBatch(View):
    batch_id: str
    voided: list[str]
    already_voided: list[str]
    refused: list[RefusedNote]


class BatchVoidPreview(View):
    voidable: int
    approved: int
    kept: dict[Literal[BATCH_REFUSALS], int]
