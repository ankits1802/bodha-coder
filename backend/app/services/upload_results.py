from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

__all__ = ["UploadResult", "combined_results"]


@dataclass(frozen=True)
class UploadResult:
    batch_ids: list[str]
    accepted: list[str]
    duplicates: list[str]
    sent_before: list[str] = field(default_factory=list)
    same_visits: list[str] = field(default_factory=list)
    run_id: str | None = None

    @property
    def batch_id(self) -> str | None:
        return self.batch_ids[0] if self.batch_ids else None

    @property
    def sent(self) -> list[str]:
        return [*self.accepted, *self.sent_before]

    def detail(self) -> str:
        if len(self.batch_ids) == 1:
            return f"{len(self.accepted)} notes, batch {self.batch_id}"
        return f"{len(self.accepted)} notes in {len(self.batch_ids)} batches"


def combined_results(results: Sequence[UploadResult]) -> UploadResult:
    return UploadResult(
        [batch_id for result in results for batch_id in result.batch_ids],
        [name for result in results for name in result.accepted],
        [name for result in results for name in result.duplicates],
        [name for result in results for name in result.sent_before],
        [name for result in results for name in result.same_visits],
    )
