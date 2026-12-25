"""Authentication API endpoints using HttpOnly server-tracked sessions."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import (
    clear_session_cookie,
    get_current_session_and_user,
    set_session_cookie,
)
from app.models.user import User, UserSession
from app.schemas.auth import (
    AuthResponse,
    LoginRequest,
    MessageResponse,
    RegisterRequest,
    SessionInfoResponse,
    UserResponse,
)
from app.services.auth_service import (
    authenticate_user,
    count_active_sessions,
    register_user,
    revoke_all_sessions,
    revoke_session,
)

router = APIRouter(prefix="/auth", tags=["auth"])


def _correlation_id(request: Request) -> str:
    return getattr(request.state, "correlation_id", "unknown")


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthResponse:
    user, session, raw_token = register_user(
        db,
        email=payload.email,
        password=payload.password,
        full_name=payload.full_name,
        user_agent=request.headers.get("User-Agent"),
        ip_address=request.client.host if request.client else None,
        correlation_id=_correlation_id(request),
    )
    set_session_cookie(response, raw_token)
    return AuthResponse(
        user=UserResponse.model_validate(user),
        session=SessionInfoResponse(
            session_id=session.id,
            expires_at=session.expires_at,
            active_sessions_count=count_active_sessions(db, user),
        ),
    )


@router.post("/login", response_model=AuthResponse)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthResponse:
    user, session, raw_token = authenticate_user(
        db,
        email=payload.email,
        password=payload.password,
        user_agent=request.headers.get("User-Agent"),
        ip_address=request.client.host if request.client else None,
        correlation_id=_correlation_id(request),
    )
    set_session_cookie(response, raw_token)
    return AuthResponse(
        user=UserResponse.model_validate(user),
        session=SessionInfoResponse(
            session_id=session.id,
            expires_at=session.expires_at,
            active_sessions_count=count_active_sessions(db, user),
        ),
    )


@router.get("/me", response_model=AuthResponse)
def me(
    session_and_user: tuple[UserSession, User] = Depends(get_current_session_and_user),
    db: Session = Depends(get_db),
) -> AuthResponse:
    session, user = session_and_user
    return AuthResponse(
        user=UserResponse.model_validate(user),
        session=SessionInfoResponse(
            session_id=session.id,
            expires_at=session.expires_at,
            active_sessions_count=count_active_sessions(db, user),
        ),
    )


@router.post("/logout", response_model=MessageResponse)
def logout(
    request: Request,
    response: Response,
    session_and_user: tuple[UserSession, User] = Depends(get_current_session_and_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    session, user = session_and_user
    revoke_session(db, user=user, session=session, correlation_id=_correlation_id(request))
    clear_session_cookie(response)
    return MessageResponse(message="Signed out of current session.")


@router.post("/logout-all", response_model=MessageResponse)
def logout_all(
    request: Request,
    response: Response,
    session_and_user: tuple[UserSession, User] = Depends(get_current_session_and_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    _, user = session_and_user
    revoked_count = revoke_all_sessions(db, user=user, correlation_id=_correlation_id(request))
    clear_session_cookie(response)
    return MessageResponse(message=f"Signed out of all sessions ({revoked_count} revoked).")
