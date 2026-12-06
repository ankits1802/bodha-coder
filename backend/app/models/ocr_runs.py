from sqlalchemy import CheckConstraint, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, LedgerMixin, one_of

OCR_READ, OCR_NOT_NEEDED, OCR_REFUSED = "read", "not_needed", "refused"
OCR_OUTCOMES = (OCR_READ, OCR_NOT_NEEDED, OCR_REFUSED)
OCR_ENGINE_LENGTH = 16


class OcrRun(LedgerMixin, Base):
    __tablename__ = "ocr_runs"
    __table_args__ = (
        UniqueConstraint("note_id", "file_sha256"),
        one_of("outcome", OCR_OUTCOMES),
        CheckConstraint("pages_read >= 0 AND pages_skipped >= 0", name="pages_min"),
        CheckConstraint(f"(outcome = '{OCR_READ}') = (words_key IS NOT NULL)", name="words_kept"),
    )
    note_id: Mapped[str] = mapped_column(ForeignKey("notes.id"))
    file_sha256: Mapped[str] = mapped_column(String(64))
    outcome: Mapped[str] = mapped_column(String(12))
    engine: Mapped[str | None] = mapped_column(String(OCR_ENGINE_LENGTH))
    pages_read: Mapped[int] = mapped_column(Integer)
    pages_skipped: Mapped[int] = mapped_column(Integer)
    words_key: Mapped[str | None] = mapped_column(String(300))
