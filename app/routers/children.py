from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.core.logging import get_guidance_logger
from app.db.database import get_db
from app.models.user import User
from app.schemas.child import (
    ChildProfileCreateRequest,
    ChildProfileResponse,
    ChildProfileUpdateRequest,
)
from app.schemas.rag import RagSearchMetricsResponse
from app.schemas.top_of_mind import (
    AgeStageResponse,
    DevelopmentSkillResponse,
    TopOfMindCardResponse,
    TopOfMindResponse,
)
from app.services.child_service import (
    ChildProfileNotFoundError,
    create_child_profile,
    delete_child_profile,
    get_child_profile,
    list_child_profiles,
    update_child_profile,
)
from app.services.rag_service import RagSearchError
from app.services.top_of_mind_service import get_top_of_mind

router = APIRouter(prefix="/children", tags=["children"])
logger = get_guidance_logger()


@router.post("", response_model=ChildProfileResponse, status_code=status.HTTP_201_CREATED)
def create_child(
    payload: ChildProfileCreateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ChildProfileResponse:
    return create_child_profile(
        db,
        current_user.id,
        name=payload.name,
        age_months=payload.age_months,
        preferences=payload.preferences,
        development_focus_areas=payload.development_focus_areas,
    )


@router.get("", response_model=list[ChildProfileResponse])
def list_children(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> list[ChildProfileResponse]:
    return list_child_profiles(db, current_user.id)


@router.get("/{child_id}", response_model=ChildProfileResponse)
def get_child(
    child_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ChildProfileResponse:
    try:
        return get_child_profile(db, current_user.id, child_id)
    except ChildProfileNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Child profile not found",
        ) from exc


@router.get("/{child_id}/top-of-mind", response_model=TopOfMindResponse)
def get_child_top_of_mind(
    child_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> TopOfMindResponse:
    try:
        child = get_child_profile(db, current_user.id, child_id)
    except ChildProfileNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Child profile not found",
        ) from exc

    try:
        result = get_top_of_mind(db, child)
    except RagSearchError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except Exception as exc:
        logger.exception("Top-of-mind failed for child_id=%s", child_id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Top-of-mind failed: {exc}",
        ) from exc

    return TopOfMindResponse(
        child_id=result.child_id,
        child_name=result.child_name,
        age_stage=AgeStageResponse(**result.age_stage.__dict__),
        mastered_skills=[
            DevelopmentSkillResponse(**skill.__dict__) for skill in result.mastered_skills
        ],
        working_on_skills=[
            DevelopmentSkillResponse(**skill.__dict__) for skill in result.working_on_skills
        ],
        articles=[TopOfMindCardResponse(**card.__dict__) for card in result.articles],
        message=result.message,
        disclaimer=result.disclaimer,
        metrics=RagSearchMetricsResponse(**result.metrics.__dict__),
        age_filter_applied=result.age_filter_applied,
    )


@router.patch("/{child_id}", response_model=ChildProfileResponse)
def patch_child(
    child_id: int,
    payload: ChildProfileUpdateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ChildProfileResponse:
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="No fields provided for update",
        )
    try:
        return update_child_profile(db, current_user.id, child_id, updates)
    except ChildProfileNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Child profile not found",
        ) from exc


@router.delete("/{child_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_child(
    child_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> None:
    try:
        delete_child_profile(db, current_user.id, child_id)
    except ChildProfileNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Child profile not found",
        ) from exc
