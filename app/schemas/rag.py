from pydantic import BaseModel, Field

from app.schemas.guidance import GuidanceMetricsResponse


class RagSearchRequest(BaseModel):
    query: str = Field(min_length=3, max_length=2000)
    category: str | None = Field(default=None, max_length=100)
    subcategory: str | None = Field(default=None, max_length=100)
    safety_level: str | None = Field(default=None, max_length=50)
    age_months: int | None = Field(default=None, ge=0, le=216)
    top_k: int | None = Field(default=None, ge=1, le=20)


class RagSearchMatchResponse(BaseModel):
    document_id: int
    title: str
    content: str
    category: str
    subcategory: str
    source_name: str
    source_url: str
    safety_level: str
    similarity_score: float
    age_min_months: int | None = None
    age_max_months: int | None = None


class RagSearchMetricsResponse(BaseModel):
    latency_ms: int
    top_k: int
    storage_mode: str
    match_count: int
    min_score: float | None
    max_score: float | None


class RagSearchResponse(BaseModel):
    query: str
    matches: list[RagSearchMatchResponse]
    metrics: RagSearchMetricsResponse
