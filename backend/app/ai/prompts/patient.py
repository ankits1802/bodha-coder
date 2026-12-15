from __future__ import annotations

from collections.abc import Sequence

from app.ai.page_transcripts import page_markers

__all__ = ["EXTRACTED_TEXT_TASK", "PATIENT_TASK", "render_scanned_pages_task"]

PATIENT_TASK = """
Return the patient facts exactly as the note states them:
- name: the patient's name as written, or null when the note does not give it
- age: the age in whole years as the note states it; when the note gives only a date of birth, the age on the
  dateOfService; null when neither is stated
- sex: as written (for example "female" or "M"), or null when the note does not state it. Never infer it from a
  name or a diagnosis.
- birth_date: the date of birth as YYYY-MM-DD only when the note states it; null otherwise. Never work it out from
  the age.
"""

EXTRACTED_TEXT_TASK = """
Transcribe the full readable text of the attached PDF, verbatim and in reading order: every heading, label, line
and value on every page, handwriting and the words written in pictures, diagrams and stamps included, without
summarising, correcting, reordering or leaving anything out. Separate sections and pages with line breaks.
Transcribe text only: do not describe pictures, and add nothing that is not on the page. Every other task reviews
the note this text records, and its evidence quotes must appear in this text exactly.
"""

_SCANNED_PAGES_TASK = """
These pages of the attached PDF are pictures with no text layer, so the text between <clinical_note> and
</clinical_note> lacks them: {markers}. Transcribe each of these pages and nothing else, verbatim and in reading
order: every heading, label, line and value, handwriting and the words written in pictures, diagrams and stamps
included, without summarising, correcting, reordering or leaving anything out. Start each page with a line of its
own that reads exactly its marker as listed above, even when the page has no words. A marker counts pages by their
place in the PDF file, the file's first page being page 1, whatever page number is printed on them. Transcribe text
only: do not describe pictures, and add nothing that is not on the page. Other tasks may quote evidence from this
transcription; their quotes must appear in it exactly.
"""


def render_scanned_pages_task(pages: Sequence[int]) -> str:
    return _SCANNED_PAGES_TASK.replace("{markers}", page_markers(pages))
