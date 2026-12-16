import json
from collections.abc import Iterable, Mapping, Sequence
from typing import Any, NamedTuple

import sqlalchemy as sa
from alembic import op

revision = "0056"
down_revision = "0055"
branch_labels = None
depends_on = None

RULES = "audit_project_rules"
PROJECTS = "audit_projects"
HITS = "audit_rule_hits"
OPEN = "open"
CUSTOM, BILLED, ALL_OF = "custom", "billed_code_in", "all_of"
ROS_MINIMAL, EXAM_BELOW, EXAM_VITALS = "ros_minimal", "exam_systems_below", "exam_vitals_only"
RETIRED = (ROS_MINIMAL, EXAM_BELOW, EXAM_VITALS)
PROPOSED, REMOVED = "proposed", "removed"
LOCK_TIMEOUT = "SET LOCAL lock_timeout = '30s'"
MAINTENANCE_ON = "SET LOCAL bodha.maintenance = 'on'"
MAINTENANCE_OFF = "SET LOCAL bodha.maintenance = 'off'"
READ_RULES = (
    f"SELECT stored.id, stored.kind, stored.params::text, stored.status, project.status <> '{OPEN}' "
    f"FROM {RULES} AS stored JOIN {PROJECTS} AS project ON project.id = stored.project_id "
    "ORDER BY stored.created_at, stored.id"
)
ASK = f"UPDATE {RULES} SET kind = '{CUSTOM}', params = CAST(:params AS jsonb) WHERE id = :id"
RETIRE = (
    f"UPDATE {RULES} SET status = '{REMOVED}', removed_at = clock_timestamp(), approved_by = NULL, "
    "approved_at = NULL WHERE id = :id"
)
FORGET_HITS = f"DELETE FROM {HITS} WHERE rule_id = :id"
QUESTIONS_KEPT = f"SELECT count(*) FROM {RULES} WHERE kind = '{CUSTOM}'"
DOWNGRADE_REFUSED = "rules written as questions exist; 0056 is not downgraded"
NUMBER_WORDS = {
    2: "two",
    3: "three",
    4: "four",
    5: "five",
    6: "six",
    7: "seven",
    8: "eight",
    9: "nine",
    10: "ten",
    11: "eleven",
    12: "twelve",
    13: "thirteen",
    14: "fourteen",
    15: "fifteen",
}
SYSTEM_WORDS = {
    "ent": "ears, nose and throat",
    "hematologic/lymphatic": "hematologic and lymphatic",
    "allergic/immunologic": "allergic and immunologic",
}
ROS_QUESTION = "Does the note have a review of systems that names one body system or none?"
NO_EXAM_QUESTION = "Does the physical exam cover no body system?"
MAX_QUESTION_CHARACTERS = 300


class StoredRule(NamedTuple):
    id: str
    kind: str
    params: Mapping[str, Any]
    status: str
    closed: bool = False


class Conversion(NamedTuple):
    questions: dict[str, dict[str, Any]]
    retired_parts: list[str]
    stale_hits: list[str]


def retired_question(kind: str, params: Mapping[str, Any]) -> str:
    if kind == ROS_MINIMAL:
        return ROS_QUESTION
    if kind == EXAM_BELOW and params["count"] == 1:
        return NO_EXAM_QUESTION
    if kind == EXAM_BELOW:
        count = params["count"]
        return f"Does the physical exam cover fewer than {NUMBER_WORDS.get(count, str(count))} body systems?"
    named = [SYSTEM_WORDS.get(system, system) for system in params["systems"]]
    listed = named[0] if len(named) == 1 else f"{', '.join(named[:-1])} or {named[-1]}"
    return f"Does the physical exam of the {listed} system record only vital signs?"


def joined_questions(questions: Sequence[str]) -> str:
    clauses = [question.removesuffix("?") for question in questions]
    rest = [clause[:1].lower() + clause[1:] for clause in clauses[1:]]
    return ", and ".join([clauses[0], *rest]) + "?"


def part_ids(rule: StoredRule) -> list[str]:
    return list(rule.params.get("rule_ids", [])) if rule.kind == ALL_OF else []


def combined_question(rule: StoredRule, by_id: Mapping[str, StoredRule]) -> dict[str, Any] | None:
    parts = [by_id.get(rule_id) for rule_id in part_ids(rule)]
    if not parts or any(part is None for part in parts):
        return None
    retired = [part for part in parts if part is not None and part.kind in RETIRED]
    billed = [part for part in parts if part is not None and part.kind == BILLED]
    if not retired or len(billed) > 1 or len(retired) + len(billed) != len(parts):
        return None
    question = joined_questions([retired_question(part.kind, part.params) for part in retired])
    if len(question) > MAX_QUESTION_CHARACTERS:
        return None
    return {"question": question, "codes": list(billed[0].params["codes"]) if billed else []}


def conversion(rules: Sequence[StoredRule]) -> Conversion:
    by_id = {rule.id: rule for rule in rules}
    questions = {
        rule.id: {"question": retired_question(rule.kind, rule.params), "codes": []}
        for rule in rules
        if rule.kind in RETIRED
    }
    combined = {rule.id: combined_question(rule, by_id) for rule in rules if rule.kind == ALL_OF}
    questions.update({rule_id: asked for rule_id, asked in combined.items() if asked is not None})
    live = [rule for rule in rules if rule.kind == ALL_OF and rule.status != REMOVED]
    folded = {part for rule in live if combined[rule.id] is not None for part in part_ids(rule)}
    still_named = {part for rule in live if combined[rule.id] is None for part in part_ids(rule)}
    retired_parts = [rule.id for rule in rules if rule.id in folded - still_named and rule.status == PROPOSED]
    reading_changed = [
        rule.id
        for rule in rules
        if rule.kind == ALL_OF and combined[rule.id] is None and set(part_ids(rule)) & set(questions)
    ]
    changed = dict.fromkeys([*questions, *retired_parts, *reading_changed])
    return Conversion(questions, retired_parts, [rule_id for rule_id in changed if not by_id[rule_id].closed])


def stored_rules(rows: Iterable[Sequence[Any]]) -> list[StoredRule]:
    return [
        StoredRule(rule_id, kind, json.loads(params), status, closed) for rule_id, kind, params, status, closed in rows
    ]


def convert(bind: sa.Connection) -> Conversion:
    found = conversion(stored_rules(bind.execute(sa.text(READ_RULES)).all()))
    if not (found.questions or found.retired_parts or found.stale_hits):
        return found
    steps = [
        (MAINTENANCE_ON, {}),
        *((ASK, {"id": rule_id, "params": json.dumps(params)}) for rule_id, params in found.questions.items()),
        *((RETIRE, {"id": rule_id}) for rule_id in found.retired_parts),
        *((FORGET_HITS, {"id": rule_id}) for rule_id in found.stale_hits),
        (MAINTENANCE_OFF, {}),
    ]
    for statement, values in steps:
        bind.execute(sa.text(statement), values)
    return found


def upgrade() -> None:
    op.execute(LOCK_TIMEOUT)
    convert(op.get_bind())


def downgrade() -> None:
    if op.get_bind().scalar(sa.text(QUESTIONS_KEPT)):
        raise RuntimeError(DOWNGRADE_REFUSED)
