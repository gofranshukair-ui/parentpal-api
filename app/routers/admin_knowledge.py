from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.core.deps import get_current_admin_user
from app.db.database import get_db
from app.models.user import User
from app.schemas.admin_rag import (
    AdminRagAnswerRequest,
    AdminRagAnswerResponse,
    AdminRagSearchRequest,
    AdminRagSearchResponse,
    EmbedDocumentsRequest,
    EmbedDocumentsResponse,
    KnowledgeDocumentCreateRequest,
    KnowledgeDocumentListItemResponse,
    KnowledgeDocumentListResponse,
    KnowledgeIngestResponse,
    KnowledgeStatsResponse,
)
from app.schemas.guidance import GuidanceMetricsResponse
from app.schemas.rag import RagSearchMatchResponse, RagSearchMetricsResponse
from app.services.knowledge_service import (
    KnowledgeDocumentNotFoundError,
    KnowledgeIngestError,
    create_document,
    delete_document,
    embed_documents,
    get_knowledge_stats,
    ingest_jsonl_content,
    list_documents,
)
from app.services.rag_generation_service import (
    RagGenerationConfigurationError,
    RagGenerationError,
    generate_rag_answer,
)
from app.services.rag_service import RagSearchError, search_knowledge_documents

router = APIRouter(prefix="/admin", tags=["admin-knowledge"])


@router.get("/stats", response_model=KnowledgeStatsResponse)
def admin_knowledge_stats(
    _: Annotated[User, Depends(get_current_admin_user)],
    db: Annotated[Session, Depends(get_db)],
) -> KnowledgeStatsResponse:
    stats = get_knowledge_stats(db)
    return KnowledgeStatsResponse(**stats.__dict__)


@router.get("/documents", response_model=KnowledgeDocumentListResponse)
def admin_list_documents(
    _: Annotated[User, Depends(get_current_admin_user)],
    db: Annotated[Session, Depends(get_db)],
    category: str | None = None,
    subcategory: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> KnowledgeDocumentListResponse:
    result = list_documents(
        db,
        category=category,
        subcategory=subcategory,
        limit=limit,
        offset=offset,
    )
    return KnowledgeDocumentListResponse(
        items=[KnowledgeDocumentListItemResponse(**item.__dict__) for item in result.items],
        total=result.total,
        limit=result.limit,
        offset=result.offset,
    )


@router.post("/documents", response_model=KnowledgeDocumentListItemResponse, status_code=status.HTTP_201_CREATED)
def admin_create_document(
    payload: KnowledgeDocumentCreateRequest,
    _: Annotated[User, Depends(get_current_admin_user)],
    db: Annotated[Session, Depends(get_db)],
) -> KnowledgeDocumentListItemResponse:
    document = create_document(db, payload)
    return KnowledgeDocumentListItemResponse(
        id=document.id,
        category=document.category,
        subcategory=document.subcategory,
        title=document.title,
        safety_level=document.safety_level,
        source_name=document.source_name,
        has_embedding=False,
        content_type=document.content_type,
        age_min_months=document.age_min_months,
        age_max_months=document.age_max_months,
    )


@router.delete("/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def admin_delete_document(
    document_id: int,
    _: Annotated[User, Depends(get_current_admin_user)],
    db: Annotated[Session, Depends(get_db)],
) -> None:
    try:
        delete_document(db, document_id)
    except KnowledgeDocumentNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found") from exc


@router.post("/ingest/jsonl", response_model=KnowledgeIngestResponse)
async def admin_ingest_jsonl(
    _: Annotated[User, Depends(get_current_admin_user)],
    db: Annotated[Session, Depends(get_db)],
    file: UploadFile = File(...),
) -> KnowledgeIngestResponse:
    content = (await file.read()).decode("utf-8")
    try:
        inserted = ingest_jsonl_content(db, content)
    except KnowledgeIngestError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return KnowledgeIngestResponse(inserted_count=inserted)


@router.post("/embeddings/generate", response_model=EmbedDocumentsResponse)
def admin_generate_embeddings(
    payload: EmbedDocumentsRequest,
    _: Annotated[User, Depends(get_current_admin_user)],
    db: Annotated[Session, Depends(get_db)],
) -> EmbedDocumentsResponse:
    try:
        count = embed_documents(db, document_ids=payload.document_ids)
    except KnowledgeIngestError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    return EmbedDocumentsResponse(embedded_count=count)


@router.post("/rag/search", response_model=AdminRagSearchResponse)
def admin_rag_search(
    payload: AdminRagSearchRequest,
    _: Annotated[User, Depends(get_current_admin_user)],
    db: Annotated[Session, Depends(get_db)],
) -> AdminRagSearchResponse:
    try:
        result = search_knowledge_documents(
            db,
            query=payload.query,
            top_k=payload.top_k,
            category=payload.category,
            subcategory=payload.subcategory,
            safety_level=payload.safety_level,
            age_months=payload.age_months,
        )
    except RagSearchError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc

    return AdminRagSearchResponse(
        query=result.query,
        matches=[RagSearchMatchResponse(**match.__dict__) for match in result.matches],
        metrics=RagSearchMetricsResponse(**result.metrics.__dict__),
    )


@router.post("/rag/answer", response_model=AdminRagAnswerResponse)
def admin_rag_answer(
    payload: AdminRagAnswerRequest,
    _: Annotated[User, Depends(get_current_admin_user)],
    db: Annotated[Session, Depends(get_db)],
) -> AdminRagAnswerResponse:
    try:
        result = generate_rag_answer(
            db,
            query=payload.query,
            top_k=payload.top_k,
            category=payload.category,
            subcategory=payload.subcategory,
            safety_level=payload.safety_level,
            age_months=payload.age_months,
        )
    except RagGenerationConfigurationError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except RagGenerationError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc

    generation_metrics = None
    retrieval_metrics = None
    if result.metrics is not None:
        generation_metrics = GuidanceMetricsResponse(
            latency_ms=result.metrics.generation_latency_ms,
            model=result.metrics.model,
            prompt_tokens=result.metrics.prompt_tokens,
            completion_tokens=result.metrics.completion_tokens,
            total_tokens=result.metrics.total_tokens,
            estimated_cost_usd=result.metrics.estimated_cost_usd,
        )
        retrieval_metrics = RagSearchMetricsResponse(**result.metrics.retrieval.__dict__)

    return AdminRagAnswerResponse(
        query=result.query,
        answer_summary=result.answer_summary,
        key_points=result.key_points,
        sources_used=result.sources_used,
        matches=[RagSearchMatchResponse(**match.__dict__) for match in result.matches],
        low_confidence=result.low_confidence,
        disclaimer=result.disclaimer,
        metrics=generation_metrics,
        retrieval_metrics=retrieval_metrics,
    )
