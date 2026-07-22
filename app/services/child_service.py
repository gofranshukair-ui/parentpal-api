from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.child import ChildProfile


class ChildProfileNotFoundError(Exception):
    """Raised when a child profile does not exist for the given user."""


def list_child_profiles(db: Session, user_id: int) -> list[ChildProfile]:
    stmt = (
        select(ChildProfile)
        .where(ChildProfile.user_id == user_id)
        .order_by(ChildProfile.created_at.asc())
    )
    return list(db.scalars(stmt).all())


def get_child_profile(
    db: Session,
    user_id: int,
    child_id: int,
) -> ChildProfile:
    child = db.scalar(
        select(ChildProfile).where(
            ChildProfile.id == child_id,
            ChildProfile.user_id == user_id,
        )
    )
    if child is None:
        raise ChildProfileNotFoundError
    return child


def create_child_profile(
    db: Session,
    user_id: int,
    *,
    name: str,
    age_months: int,
    preferences: dict[str, Any] | None = None,
    development_focus_areas: list[str] | None = None,
) -> ChildProfile:
    child = ChildProfile(
        user_id=user_id,
        name=name,
        age_months=age_months,
        preferences=preferences or {},
        development_focus_areas=development_focus_areas or [],
    )
    db.add(child)
    db.commit()
    db.refresh(child)
    return child


def update_child_profile(
    db: Session,
    user_id: int,
    child_id: int,
    updates: dict[str, Any],
) -> ChildProfile:
    child = get_child_profile(db, user_id, child_id)
    for field, value in updates.items():
        setattr(child, field, value)
    db.commit()
    db.refresh(child)
    return child


def delete_child_profile(db: Session, user_id: int, child_id: int) -> None:
    child = get_child_profile(db, user_id, child_id)
    db.delete(child)
    db.commit()
