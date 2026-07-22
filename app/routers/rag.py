from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.db.database import get_db
from app.models.user import User
from app.schemas.rag import (
    RagSearchMatchResponse,
    RagSearchMetricsResponse,
    RagSearchRequest,
    RagSearchResponse,
)
from app.services.rag_service import RagSearchError, search_knowledge_documents

router = APIRouter(prefix="/rag", tags=["rag"])


@router.post("/search", response_model=RagSearchResponse)
def search_knowledge_base(
    payload: RagSearchRequest,
    _: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> RagSearchResponse:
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
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc

    return RagSearchResponse(
        query=result.query,
        matches=[RagSearchMatchResponse(**match.__dict__) for match in result.matches],
        metrics=RagSearchMetricsResponse(**result.metrics.__dict__),
    )
