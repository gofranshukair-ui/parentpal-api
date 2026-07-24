from pydantic import BaseModel, Field

from app.schemas.guidance import GuidanceMetricsResponse
from app.schemas.knowledge import KnowledgeDocumentIngestRecord
from app.schemas.rag import RagSearchMatchResponse, RagSearchMetricsResponse, RagSearchRequest


class KnowledgeStatsResponse(BaseModel):
    total_documents: int
    documents_with_embeddings: int
    documents_missing_embeddings: int
    storage_mode: str


class KnowledgeDocumentListItemResponse(BaseModel):
    id: int
    category: str
    subcategory: str
    title: str
    safety_level: str
    source_name: str
    has_embedding: bool
    content_type: str
    age_min_months: int | None = None
    age_max_months: int | None = None


class KnowledgeDocumentListResponse(BaseModel):
    items: list[KnowledgeDocumentListItemResponse]
    total: int
    limit: int
    offset: int


class KnowledgeIngestResponse(BaseModel):
    inserted_count: int


class EmbedDocumentsRequest(BaseModel):
    document_ids: list[int] | None = None


class EmbedDocumentsResponse(BaseModel):
    embedded_count: int


class AdminRagSearchRequest(RagSearchRequest):
    pass


class AdminRagSearchResponse(BaseModel):
    query: str
    matches: list[RagSearchMatchResponse]
    metrics: RagSearchMetricsResponse


class AdminRagAnswerRequest(BaseModel):
    query: str = Field(min_length=3, max_length=2000)
    category: str | None = Field(default=None, max_length=100)
    subcategory: str | None = Field(default=None, max_length=100)
    safety_level: str | None = Field(default=None, max_length=50)
    age_months: int | None = Field(default=None, ge=0, le=216)
    top_k: int | None = Field(default=None, ge=1, le=20)


class AdminRagAnswerResponse(BaseModel):
    query: str
    answer_summary: str
    key_points: list[str]
    sources_used: list[str]
    matches: list[RagSearchMatchResponse]
    low_confidence: bool
    disclaimer: str
    metrics: GuidanceMetricsResponse | None = None
    retrieval_metrics: RagSearchMetricsResponse | None = None


class KnowledgeDocumentCreateRequest(KnowledgeDocumentIngestRecord):
    pass
