from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

__all__ = ["FileScore", "report", "score"]


@dataclass(frozen=True)
class FileScore:
    id: str
    shape: str
    several: bool
    flagged: bool | None
    exact: bool
    missed: int
    extra: int
    pages_wrong: int
    mixed_patients: int
    sure: bool


def score(case: Mapping[str, Any], found: Mapping[str, Any]) -> FileScore:
    truth, got = [set(pages) for pages in case["notes"]], [set(pages) for pages in found["notes"]]
    starts, read_starts = {min(pages) for pages in truth}, {min(pages) for pages in got}
    first = min(starts)
    patient_of = {page: name for pages, name in zip(truth, case["patients"], strict=True) for page in pages}
    return FileScore(
        id=case["id"],
        shape=case["shape"],
        several=len(truth) > 1,
        flagged=found["flagged"],
        exact=sorted(map(sorted, truth)) == sorted(map(sorted, got)),
        missed=len(starts - read_starts - {first}),
        extra=len(read_starts - starts - {min(read_starts, default=first)}),
        pages_wrong=_pages_wrong(truth, got, set(case["left_out"])),
        mixed_patients=sum(len({patient_of[page] for page in pages if page in patient_of}) > 1 for pages in got),
        sure=not found["problems"],
    )


def _pages_wrong(truth: Sequence[set[int]], got: Sequence[set[int]], left_out: set[int]) -> int:
    free, right = list(got), 0
    for pages in sorted(truth, key=len, reverse=True):
        best = max(free, key=lambda found: len(found & pages), default=set())
        right += len(best & pages)
        if best:
            free.remove(best)
    held = set().union(*got)
    return sum(map(len, truth)) - right + len(left_out & held)


def report(scores: Sequence[FileScore]) -> str:
    several, single = [row for row in scores if row.several], [row for row in scores if not row.several]
    lines = [
        f"files read: {len(scores)}, {len(several)} with several notes, {len(single)} with one",
        f"split exactly right: {_share(sum(row.exact for row in several), len(several))} with several notes, "
        f"{_share(sum(row.exact for row in single), len(single))} with one",
        f"note starts missed: {sum(row.missed for row in scores)}, added: {sum(row.extra for row in scores)}",
        f"pages in the wrong note: {sum(row.pages_wrong for row in scores)}",
        f"notes mixing two patients: {sum(row.mixed_patients for row in scores)}",
        f"wrong with no warning: {_names([row for row in scores if row.sure and not row.exact])}",
        f"asked to look though right: {_share(sum(not row.sure and row.exact for row in scores), len(scores))}",
        f"upload check, several notes let through: {_names([row for row in several if row.flagged is False])}",
        f"upload check, one note held: {_names([row for row in single if row.flagged])}",
        f"upload check gave no answer: {sum(row.flagged is None for row in scores)}",
    ]
    shapes: dict[str, list[FileScore]] = defaultdict(list)
    for row in scores:
        shapes[row.shape].append(row)
    lines += [f"  {shape}: {_share(sum(row.exact for row in rows), len(rows))}" for shape, rows in shapes.items()]
    return "\n".join(lines)


def _share(part: int, whole: int) -> str:
    return f"{part} of {whole}"


def _names(rows: Sequence[FileScore]) -> str:
    return f"{len(rows)} ({', '.join(row.id for row in rows)})" if rows else "0"
