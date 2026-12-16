from typing import Any

from sqlalchemy import BigInteger, ForeignKey, Index, Integer, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, LedgerMixin

FILE_READ_MODEL_LENGTH = 60
FILE_READ_VERSION_LENGTH = 16
DIGEST_LENGTH = 64


class FileRead(LedgerMixin, Base):
    __tablename__ = "file_reads"
    __table_args__ = (
        Index("ix_file_reads_request", "practice_id", "request_sha256"),
        Index("ix_file_reads_file", "practice_id", "file_sha256", "created_at"),
        Index("ix_file_reads_created", "created_at"),
    )
    practice_id: Mapped[str] = mapped_column(ForeignKey("practices.id"))
    file_sha256: Mapped[str] = mapped_column(String(DIGEST_LENGTH))
    request_sha256: Mapped[str] = mapped_column(String(DIGEST_LENGTH))
    prompt_version: Mapped[str] = mapped_column(String(FILE_READ_VERSION_LENGTH))
    model: Mapped[str] = mapped_column(String(FILE_READ_MODEL_LENGTH))
    input_tokens: Mapped[int] = mapped_column(Integer)
    output_tokens: Mapped[int] = mapped_column(Integer)
    cost_microusd: Mapped[int | None] = mapped_column(BigInteger)
    price_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    answer: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
