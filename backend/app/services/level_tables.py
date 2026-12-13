from __future__ import annotations

from dataclasses import dataclass

from app.codes.em import MDM_LEVELS, code_by_mdm, em_position
from app.codes.mdm import ELEMENTS, level_rank
from app.codes.mdm_tables import CHECKLIST, CONVENTION_ITEMS, TABLE_ITEMS, TABLES, ChecklistRow, qualifying_rule
from app.services.counted_items import CountedItem
from app.services.em_evidence import EvidenceCount
from app.services.level_card import needed_mdm

__all__ = ["NOT_MENTIONED", "ONLY_WORK_DONE", "YES", "LevelBasis", "checklist_marks", "level_recommendation"]

STRAIGHTFORWARD, LOW, MODERATE, HIGH = MDM_LEVELS
YES = "yes"
NOT_MENTIONED = "not_mentioned"
ONLY_WORK_DONE = "Document only work actually done at this visit."
ROMAN = ("i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x")
STABLE_CHRONIC = "stable_chronic"
STABLE_PAIR = 2


def checklist_marks(count: EvidenceCount) -> list[dict[str, str]]:
    return [
        {"table": TABLES[row.element], "item": row.label, "mark": YES if _marked(row, count) else NOT_MENTIONED}
        for row in CHECKLIST
    ]


@dataclass(frozen=True)
class LevelBasis:
    conventions: bool = True
    timed: bool = False
    time_need: str | None = None


DEFAULT_BASIS = LevelBasis()


def level_recommendation(
    count: EvidenceCount, supported: str | None, target: str | None, basis: LevelBasis = DEFAULT_BASIS
) -> str | None:
    goal = needed_mdm(target)
    if count.mdm is None or supported is None or goal is None or level_rank(goal) <= level_rank(count.mdm):
        return None
    tables = [
        _table_text(element, goal, conventions=basis.conventions)
        for element in ELEMENTS
        if _short(count, element, goal)
    ]
    by_time = f" Or document {basis.time_need}." if basis.time_need else ""
    shown = _supported_line(count.mdm, supported, timed=basis.timed)
    return f"{shown} To meet {goal} MDM, document: {'; and/or '.join(tables)}.{by_time} {ONLY_WORK_DONE}"


def _supported_line(mdm: str, supported: str, *, timed: bool) -> str:
    if timed:
        return f"Documentation supports only {supported} by total time ({mdm} MDM)."
    if _code_at(supported, mdm) != supported:
        return f"Documentation supports only {supported} ({mdm} MDM)."
    return f"Documentation supports only {mdm} MDM – {supported}."


def _marked(row: ChecklistRow, count: EvidenceCount) -> bool:
    counted = [item for item in count.items if item.element == row.element and item.counted]
    if row.kinds:
        return any(item.kind in row.kinds for item in counted)
    if row.element == "problems" and row.level == MODERATE and _stable_pair(counted):
        return True
    return any(item.level is not None and _row_level(item.level) == row.level for item in counted)


def _stable_pair(counted: list[CountedItem]) -> bool:
    return sum(item.kind == STABLE_CHRONIC for item in counted) >= STABLE_PAIR


def _row_level(level: str) -> str:
    return LOW if level == STRAIGHTFORWARD else level


def _short(count: EvidenceCount, element: str, goal: str) -> bool:
    shown = count.level_of(element)
    return shown is None or level_rank(shown) < level_rank(goal)


def _table_text(element: str, goal: str, *, conventions: bool) -> str:
    items = TABLE_ITEMS[element].get(goal, ())
    if conventions and element in CONVENTION_ITEMS:
        items = (*items, *CONVENTION_ITEMS[element].get(goal, ()))
    listed = " ".join(f"({ROMAN[index]}) {item}" for index, item in enumerate(items))
    return f"{TABLES[element]} ({qualifying_rule(element, goal)}): {listed}"


def _code_at(code: str, mdm: str) -> str:
    position = em_position(code)
    found = code_by_mdm(position[0], mdm) if position else None
    return found or code
