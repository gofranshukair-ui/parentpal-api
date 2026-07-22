from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.core.logging import get_guidance_logger
from app.db.database import get_db
from app.models.user import User
from app.schemas.sos import SosGuidanceRequestSchema, SosGuidanceResponse
from app.services.child_service import ChildProfileNotFoundError
from app.services.openai_service import OpenAIServiceError
from app.services.sos_service import (
    SosConfigurationError,
    SosRetrievalError,
    request_sos_guidance,
)

router = APIRouter(prefix="/sos", tags=["sos"])
logger = get_guidance_logger()


@router.post("", response_model=SosGuidanceResponse)
def request_sos(
    payload: SosGuidanceRequestSchema,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> SosGuidanceResponse:
    try:
        result = request_sos_guidance(
            db,
            user=current_user,
            child_id=payload.child_id,
            situation_category=payload.situation_category,
            user_description=payload.user_description,
        )
        return SosGuidanceResponse(**result)
    except ChildProfileNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Child profile not found",
        ) from exc
    except SosConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except SosRetrievalError as exc:
        logger.exception("SOS retrieval failed user_id=%s", current_user.id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except OpenAIServiceError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to generate SOS guidance at this time",
        ) from exc
