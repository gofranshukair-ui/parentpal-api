from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ChildProfileCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    age_months: int = Field(ge=0, le=216)
    preferences: dict[str, Any] = Field(default_factory=dict)
    development_focus_areas: list[str] = Field(default_factory=list)


class ChildProfileUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    age_months: int | None = Field(default=None, ge=0, le=216)
    preferences: dict[str, Any] | None = None
    development_focus_areas: list[str] | None = None


class ChildProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    name: str
    age_months: int
    preferences: dict[str, Any]
    development_focus_areas: list[str]
    created_at: datetime
    updated_at: datetime
