from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Integer, JSON, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class ChildProfile(Base):
    __tablename__ = "child_profiles"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
    )
    name: Mapped[str] = mapped_column(String(255))
    age_months: Mapped[int] = mapped_column(Integer)
    preferences: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    development_focus_areas: Mapped[list[str]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )

    user: Mapped["User"] = relationship(back_populates="children")
    conversations: Mapped[list["Conversation"]] = relationship(
        back_populates="child",
        cascade="all, delete-orphan",
    )
    sos_guidance_requests: Mapped[list["SosGuidanceRequest"]] = relationship(
        back_populates="child",
    )
