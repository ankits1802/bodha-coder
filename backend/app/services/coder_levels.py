from __future__ import annotations

import csv
import io
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.codes.em import is_em_code
from app.core.deps import Actor
from app.core.errors import Invalid
from app.models import Note, new_id
from app.models.quality import AuditCoderLevel
from app.services.audit_log import record_access
from app.services.audit_projects import project_for
from app.services.audit_rows import AuditVisit, audit_visits
from app.services.remittance_matching import same_patient

__all__ = [
    "CODER_FILE_BYTES",
    "CODER_FILE_ROWS",
    "CoderImport",
    "CoderRow",
    "coder_rows",
    "import_coder_levels",
    "matched_levels",
    "row_matches",
]

CODER_FILE_BYTES = 2 * 1024 * 1024
CODER_FILE_ROWS = 20_000
IMPORTED = "imported coder levels"
FILE_COLUMNS = ("file", "file name", "file_name", "filename", "document")
PATIENT_COLUMNS = ("patient", "patient name", "patient_name", "name")
DATE_COLUMNS = ("date of service", "date_of_service", "service date", "service_date", "dos", "date")
CODE_COLUMNS = ("coder code", "coder_code", "coder level", "coder_level", "code", "level", "cpt", "e/m")
DATE_FORMATS = ("%Y-%m-%d", "%m/%d/%Y", "%d %b %Y")
NUL = b"\x00"
NOT_A_CSV = "the coder file cannot be read as CSV: save it again as CSV with one row per note"


@dataclass(frozen=True)
class CoderRow:
    file_name: str | None
    patient: str | None
    service_date: date | None
    code: str | None


@dataclass(frozen=True)
class CoderImport:
    rows: int
    matched: int
    unmatched: int
    invalid: int


async def import_coder_levels(db: AsyncSession, actor: Actor, project_id: str, data: bytes) -> CoderImport:
    project = await project_for(db, actor, project_id)
    rows = coder_rows(data)
    matches = row_matches(rows, await audit_visits(db, Note.project_id == project.id))
    found = _levels(rows, matches)
    batch = new_id()
    for note_id, code in found.items():
        db.add(
            AuditCoderLevel(
                practice_id=project.practice_id,
                project_id=project.id,
                note_id=note_id,
                code=code,
                import_id=batch,
                imported_by=actor.user.id,
            )
        )
    invalid = sum(row.code is None for row in rows)
    matched = sum(note_id is not None for note_id in matches)
    outcome = CoderImport(len(rows), matched, len(rows) - invalid - matched, invalid)
    record_access(db, actor, IMPORTED, detail=f"project {project.id}: {outcome.matched} of {outcome.rows} rows")
    await db.commit()
    return outcome


def coder_rows(data: bytes) -> list[CoderRow]:
    if len(data) > CODER_FILE_BYTES:
        raise Invalid(f"the coder file is larger than {CODER_FILE_BYTES // (1024 * 1024)} MB")
    if NUL in data:
        raise Invalid(NOT_A_CSV)
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise Invalid("save the coder file as CSV in UTF-8") from error
    try:
        return _read_rows(csv.DictReader(io.StringIO(text)))
    except csv.Error as error:
        raise Invalid(NOT_A_CSV) from error


def matched_levels(rows: Sequence[CoderRow], visits: Sequence[AuditVisit]) -> dict[str, str]:
    return _levels(rows, row_matches(rows, visits))


def row_matches(rows: Sequence[CoderRow], visits: Sequence[AuditVisit]) -> list[str | None]:
    by_file: dict[str, list[AuditVisit]] = {}
    by_day: dict[date, list[AuditVisit]] = {}
    for visit in visits:
        by_file.setdefault(visit.file_name.casefold(), []).append(visit)
        by_day.setdefault(visit.service_date, []).append(visit)
    found = [_match(row, by_file, by_day) if row.code else None for row in rows]
    return [visit.note_id if visit else None for visit in found]


def _levels(rows: Sequence[CoderRow], matches: Sequence[str | None]) -> dict[str, str]:
    return {note_id: row.code for row, note_id in zip(rows, matches, strict=True) if note_id and row.code}


def _read_rows(reader: csv.DictReader[str]) -> list[CoderRow]:
    columns = _columns(reader.fieldnames or [])
    rows = []
    for record in reader:
        if len(rows) == CODER_FILE_ROWS:
            raise Invalid(f"the coder file has more than {CODER_FILE_ROWS} rows")
        rows.append(_row(record, columns))
    return rows


def _match(
    row: CoderRow, by_file: Mapping[str, list[AuditVisit]], by_day: Mapping[date, list[AuditVisit]]
) -> AuditVisit | None:
    named = by_file.get(row.file_name.casefold(), []) if row.file_name else []
    if len(named) == 1:
        return named[0]
    if row.service_date is None or not row.patient:
        return None
    same = [
        visit
        for visit in by_day.get(row.service_date, [])
        if same_patient(row.patient, None, visit.patient_name, visit.birth_date)
    ]
    return same[0] if len(same) == 1 else None


def _columns(headers: Sequence[str]) -> dict[str, str | None]:
    plain = {" ".join(header.casefold().split()): header for header in headers if header}
    columns = {
        key: next((plain[name] for name in names if name in plain), None)
        for key, names in (
            ("file", FILE_COLUMNS),
            ("patient", PATIENT_COLUMNS),
            ("date", DATE_COLUMNS),
            ("code", CODE_COLUMNS),
        )
    }
    if columns["code"] is None:
        raise Invalid("the coder file needs a code column")
    if columns["file"] is None and (columns["patient"] is None or columns["date"] is None):
        raise Invalid("the coder file needs a file name column, or patient and date of service columns")
    return columns


def _row(record: Mapping[str, str | None], columns: Mapping[str, str | None]) -> CoderRow:
    def cell(key: str) -> str | None:
        column = columns[key]
        value = (record.get(column) or "").strip() if column else ""
        return value or None

    code = (cell("code") or "").upper()
    return CoderRow(cell("file"), cell("patient"), _day(cell("date")), code if is_em_code(code) else None)


def _day(text: str | None) -> date | None:
    for pattern in DATE_FORMATS:
        try:
            return datetime.strptime(text or "", pattern).date()
        except ValueError:
            continue
    return None
