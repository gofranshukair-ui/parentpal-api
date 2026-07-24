from pydantic import BaseModel, Field

from app.schemas.rag import RagSearchMetricsResponse


class DevelopmentSkillResponse(BaseModel):
    document_id: int
    title: str
    summary: str
    domain: str
    age_min_months: int | None = None
    age_max_months: int | None = None


class TopOfMindCardResponse(BaseModel):
    document_id: int
    title: str
    summary: str
    subcategory: str
    source_name: str
    source_url: str
    similarity_score: float
    age_min_months: int | None = None
    age_max_months: int | None = None


class AgeStageResponse(BaseModel):
    age_months: int
    formatted_age: str
    stage_label: str


class TopOfMindResponse(BaseModel):
    child_id: int
    child_name: str
    age_stage: AgeStageResponse
    mastered_skills: list[DevelopmentSkillResponse]
    working_on_skills: list[DevelopmentSkillResponse]
    articles: list[TopOfMindCardResponse]
    message: str | None
    disclaimer: str
    metrics: RagSearchMetricsResponse
    age_filter_applied: bool = Field(
        description="True when results were filtered to documents matching the child's age in months.",
    )
