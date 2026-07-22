from pydantic import BaseModel, Field

from app.schemas.guidance import GuidanceMetricsResponse


class SosGuidanceRequestSchema(BaseModel):
    child_id: int | None = Field(default=None, gt=0)
    situation_category: str = Field(min_length=2, max_length=100)
    user_description: str | None = Field(default=None, max_length=2000)


class SosSourceResponse(BaseModel):
    document_id: int
    title: str
    source_name: str
    source_url: str
    similarity_score: float


class SosGuidanceResponse(BaseModel):
    sos_request_id: int
    emergency_priority_message: str
    retrieved_guidance_summary: str
    immediate_steps: list[str]
    what_not_to_do: list[str]
    when_to_call_emergency_services: list[str]
    sources: list[SosSourceResponse]
    disclaimer: str
    metrics: GuidanceMetricsResponse
