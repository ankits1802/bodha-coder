from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from time import monotonic

__all__ = ["Deadline"]


@dataclass(frozen=True)
class Deadline:
    ends_at: float
    clock: Callable[[], float] = monotonic

    @classmethod
    def after(cls, seconds: float, *, clock: Callable[[], float] = monotonic) -> Deadline:
        return cls(clock() + seconds, clock)

    def left(self) -> float:
        return max(0.0, self.ends_at - self.clock())

    def capped(self, seconds: float) -> float:
        return min(seconds, self.left())

    @property
    def passed(self) -> bool:
        return self.left() <= 0

    def sooner_by(self, seconds: float) -> Deadline:
        return Deadline(self.ends_at - seconds, self.clock)
