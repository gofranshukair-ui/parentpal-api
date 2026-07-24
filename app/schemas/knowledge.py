from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator

from app.models.knowledge import CONTENT_TYPE_TOP_OF_MIND

KnowledgeContentType = Literal[
    "skill_mastered",
    "skill_working_on",
    "top_of_mind",
]


class KnowledgeDocumentIngestRecord(BaseModel):
    """Schema for validating knowledge documents loaded from JSONL files."""

    model_config = ConfigDict(extra="forbid")

    category: str = Field(min_length=1, max_length=100)
    subcategory: str = Field(min_length=1, max_length=100)
    title: str = Field(min_length=1, max_length=255)
    content: str = Field(min_length=1)
    source_name: str = Field(min_length=1, max_length=255)
    source_url: HttpUrl | str = Field(min_length=1, max_length=2048)
    safety_level: str = Field(min_length=1, max_length=50)
    content_type: KnowledgeContentType = CONTENT_TYPE_TOP_OF_MIND
    age_min_months: int | None = Field(default=None, ge=0, le=216)
    age_max_months: int | None = Field(default=None, ge=0, le=216)

    @model_validator(mode="after")
    def validate_age_range(self) -> "KnowledgeDocumentIngestRecord":
        min_age = self.age_min_months
        max_age = self.age_max_months
        if (min_age is None) ^ (max_age is None):
            raise ValueError("age_min_months and age_max_months must both be set or both omitted")
        if min_age is not None and max_age is not None and min_age > max_age:
            raise ValueError("age_min_months must be less than or equal to age_max_months")
        return self
