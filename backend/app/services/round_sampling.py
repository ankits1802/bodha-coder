from __future__ import annotations

import math
import random
from collections.abc import Mapping, Sequence

__all__ = ["MIN_CODE_NOTES", "MIN_SAMPLE", "passes", "sample_size", "stratified_sample"]

MIN_CODE_NOTES = 5
MIN_SAMPLE = 5


def sample_size(total: int, percent: int) -> int:
    if total <= 0 or percent <= 0:
        return 0
    return min(total, max(MIN_SAMPLE, math.ceil(total * percent / 100)))


def passes(checked: int, misses: int, pass_percent: int) -> bool:
    return checked > 0 and (checked - misses) * 100 >= pass_percent * checked


def stratified_sample(by_code: Mapping[str, Sequence[str]], size: int, rng: random.Random) -> list[str]:
    total = sum(len(notes) for notes in by_code.values())
    if size <= 0 or total == 0:
        return []
    quotas = _quotas(by_code, min(size, total), total)
    chosen: list[str] = []
    for code in sorted(by_code):
        notes = sorted(by_code[code])
        chosen += rng.sample(notes, quotas[code])
    return chosen


def _quotas(by_code: Mapping[str, Sequence[str]], size: int, total: int) -> dict[str, int]:
    exact = {code: size * len(notes) / total for code, notes in by_code.items()}
    quotas = {code: math.floor(share) for code, share in exact.items()}
    for code in sorted(by_code, key=lambda item: (quotas[item] - exact[item], item))[: size - sum(quotas.values())]:
        quotas[code] += 1
    for code, notes in by_code.items():
        if len(notes) >= MIN_CODE_NOTES and quotas[code] == 0:
            quotas[code] = 1
    return quotas
