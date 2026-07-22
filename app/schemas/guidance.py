from pydantic import BaseModel, Field


class GuidanceAskRequest(BaseModel):
    child_id: int = Field(gt=0)
    question: str = Field(min_length=5, max_length=2000)


class GuidanceMetricsResponse(BaseModel):
    latency_ms: int
    model: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    estimated_cost_usd: float


class GuidanceAskResponse(BaseModel):
    conversation_id: int
    summary: str
    developmental_context: str
    suggested_actions: list[str]
    watch_out_for: list[str]
    when_to_seek_help: list[str]
    disclaimer: str
    metrics: GuidanceMetricsResponse
