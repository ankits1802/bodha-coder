from __future__ import annotations

from typing import Any

from sqlalchemy import CheckConstraint, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, LedgerMixin

__all__ = ["SpecialtyList"]

SPECIALTY_KEY_LENGTH = 60


class SpecialtyList(LedgerMixin, Base):
    __tablename__ = "specialty_lists"
    __table_args__ = (
        UniqueConstraint(
            "practice_id",
            "specialty",
            "provider_id",
            "revision",
            name="uq_specialty_lists_scope_revision",
            postgresql_nulls_not_distinct=True,
        ),
        CheckConstraint("revision > 0", name="revision_counts"),
        Index("ix_specialty_lists_provider_id", "provider_id"),
        Index("ix_specialty_lists_actor_id", "actor_id"),
    )
    practice_id: Mapped[str] = mapped_column(ForeignKey("practices.id"))
    specialty: Mapped[str] = mapped_column(String(SPECIALTY_KEY_LENGTH))
    provider_id: Mapped[str | None] = mapped_column(ForeignKey("providers.id"))
    revision: Mapped[int] = mapped_column(Integer)
    restored: Mapped[bool] = mapped_column(default=False)
    codes: Mapped[list[str]] = mapped_column(JSONB)
    rules: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    actor_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
