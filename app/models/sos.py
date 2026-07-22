from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Integer, JSON, Numeric, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

SOS_EMERGENCY_PRIORITY_MESSAGE = (
    "If the child is in immediate danger, call emergency services now."
)

SOS_DISCLAIMER = (
    "ParentPal SOS guidance summarizes curated content and is not a substitute for "
    "professional medical assessment or emergency services. If you are unsure about "
    "your child's safety, contact a qualified healthcare professional or emergency "
    "services immediately."
)


class SosGuidanceRequest(Base):
    __tablename__ = "sos_guidance_requests"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
    )
    child_id: Mapped[int | None] = mapped_column(
        ForeignKey("child_profiles.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    situation_category: Mapped[str] = mapped_column(String(100))
    user_description: Mapped[str | None] = mapped_column(Text, nullable=True)
    response_payload: Mapped[dict[str, Any]] = mapped_column(JSON)
    retrieval_confidence: Mapped[float | None] = mapped_column(Numeric(8, 6), nullable=True)
    model: Mapped[str] = mapped_column(String(64))
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0)
    total_tokens: Mapped[int] = mapped_column(Integer, default=0)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    estimated_cost_usd: Mapped[float] = mapped_column(Numeric(10, 6), default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )

    user: Mapped["User"] = relationship(back_populates="sos_guidance_requests")
    child: Mapped["ChildProfile | None"] = relationship(back_populates="sos_guidance_requests")
