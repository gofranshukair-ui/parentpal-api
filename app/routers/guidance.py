from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.core.logging import get_guidance_logger
from app.db.database import get_db
from app.models.user import User
from app.schemas.guidance import GuidanceAskRequest, GuidanceAskResponse
from app.services.child_service import ChildProfileNotFoundError
from app.services.guidance_safety import SafetyViolationError
from app.services.guidance_service import GuidanceConfigurationError, ask_guidance
from app.services.openai_service import OpenAIServiceError

router = APIRouter(prefix="/guidance", tags=["guidance"])
logger = get_guidance_logger()


@router.post("/ask", response_model=GuidanceAskResponse)
def ask_parenting_guidance(
    payload: GuidanceAskRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> GuidanceAskResponse:
    try:
        result = ask_guidance(
            db,
            user=current_user,
            child_id=payload.child_id,
            question=payload.question,
        )
        return GuidanceAskResponse(**result)
    except SafetyViolationError as exc:
        logger.warning(
            "Guidance safety block user_id=%s child_id=%s code=%s",
            current_user.id,
            payload.child_id,
            exc.code,
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except ChildProfileNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Child profile not found",
        ) from exc
    except GuidanceConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except OpenAIServiceError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to generate guidance at this time",
        ) from exc
