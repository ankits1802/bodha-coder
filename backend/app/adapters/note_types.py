from __future__ import annotations

__all__ = ["DOCX_SUFFIX", "DOCX_TYPE", "NOTE_FILE_TYPES", "NOTE_SUFFIXES", "PDF_SUFFIX", "PDF_TYPE", "is_note_file"]

PDF_TYPE = "application/pdf"
PDF_SUFFIX = ".pdf"
DOCX_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
DOCX_SUFFIX = ".docx"
NOTE_SUFFIXES = (PDF_SUFFIX, DOCX_SUFFIX)
NOTE_FILE_TYPES = (PDF_TYPE, DOCX_TYPE)


def is_note_file(name: str, content_type: str = "") -> bool:
    return content_type.strip().lower() in NOTE_FILE_TYPES or name.lower().endswith(NOTE_SUFFIXES)
