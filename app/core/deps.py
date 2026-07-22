from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import decode_access_token
from app.db.database import get_db
from app.models.user import User
from app.services.auth_service import get_user_by_id

settings = get_settings()
oauth2_scheme = OAuth2PasswordBearer(
    tokenUrl=f"{settings.api_v1_prefix}/auth/token",
)

ADMIN_SESSION_KEY = "admin_user_id"


async def get_current_user(
    token: Annotated[str, Depends(oauth2_scheme)],
    db: Annotated[Session, Depends(get_db)],
) -> User:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = decode_access_token(token)
        user_id = payload.get("sub")
        if user_id is None:
            raise credentials_exception
        parsed_user_id = int(user_id)
    except (ValueError, TypeError):
        raise credentials_exception from None

    user = get_user_by_id(db, parsed_user_id)
    if user is None or not user.is_active:
        raise credentials_exception
    return user


async def get_current_admin_user(
    current_user: Annotated[User, Depends(get_current_user)],
) -> User:
    if not current_user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required",
        )
    return current_user


def get_admin_session_user(request: Request, db: Session) -> User | None:
    user_id = request.session.get(ADMIN_SESSION_KEY)
    if user_id is None:
        return None
    user = get_user_by_id(db, int(user_id))
    if user is None or not user.is_active or not user.is_admin:
        return None
    return user
