from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field

__all__ = [
    "DETAIL_P95_SECONDS",
    "LIST_P95_SECONDS",
    "PROJECT_P95_SECONDS",
    "UPLOAD_P95_SECONDS",
    "Timing",
    "percentile",
    "table_lines",
    "timing_view",
]

LIST_P95_SECONDS = 1.5
DETAIL_P95_SECONDS = 1.5
PROJECT_P95_SECONDS = 2.0
UPLOAD_P95_SECONDS = 30.0
HEADINGS = ("measured", "samples", "p50 ms", "p95 ms", "max ms", "limit ms", "result")
NAME_WIDTH = 46
FIGURE_WIDTH = 9


@dataclass
class Timing:
    name: str
    limit: float
    seconds: list[float] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def p50(self) -> float | None:
        return percentile(self.seconds, 0.5) if self.seconds else None

    @property
    def p95(self) -> float | None:
        return percentile(self.seconds, 0.95) if self.seconds else None

    @property
    def longest(self) -> float | None:
        return max(self.seconds) if self.seconds else None

    @property
    def passed(self) -> bool:
        return not self.errors and self.p95 is not None and self.p95 < self.limit

    def problems(self) -> list[str]:
        found = [f"{self.name}: {error}" for error in self.errors]
        if self.p95 is None and not self.errors:
            found.append(f"{self.name}: no sample")
        elif self.p95 is not None and self.p95 >= self.limit:
            found.append(f"{self.name}: p95 {self.p95 * 1000:.0f} ms is not under {self.limit * 1000:.0f} ms")
        return found


def percentile(samples: Sequence[float], fraction: float) -> float:
    if not samples:
        raise ValueError("a percentile needs at least one sample")
    if not 0 < fraction <= 1:
        raise ValueError(f"a percentile is a fraction above 0 and up to 1, not {fraction}")
    ordered = sorted(samples)
    return ordered[math.ceil(fraction * len(ordered)) - 1]


def timing_view(timing: Timing) -> dict[str, object]:
    return {
        "name": timing.name,
        "samples": len(timing.seconds),
        "p50_ms": _milliseconds(timing.p50),
        "p95_ms": _milliseconds(timing.p95),
        "max_ms": _milliseconds(timing.longest),
        "limit_ms": _milliseconds(timing.limit),
        "passed": timing.passed,
        "errors": list(timing.errors),
    }


def table_lines(timings: Sequence[Timing]) -> list[str]:
    rows = [HEADINGS, *(_row(timing) for timing in timings)]
    return [_line(row) for row in rows]


def _row(timing: Timing) -> tuple[str, ...]:
    view = timing_view(timing)
    figures = (view["samples"], view["p50_ms"], view["p95_ms"], view["max_ms"], view["limit_ms"])
    return (timing.name, *("-" if value is None else str(value) for value in figures), _result(timing))


def _result(timing: Timing) -> str:
    if timing.passed:
        return "pass"
    return "error" if timing.errors else "FAIL"


def _line(row: Sequence[str]) -> str:
    name, *figures, result = row
    return name.ljust(NAME_WIDTH) + "".join(figure.rjust(FIGURE_WIDTH) for figure in figures) + "  " + result


def _milliseconds(seconds: float | None) -> int | None:
    return None if seconds is None else round(seconds * 1000)
