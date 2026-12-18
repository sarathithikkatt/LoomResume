"""
Optional JWT and API-Key authentication helpers for LoomResume.

When settings.AUTH_ENABLED is False (default for local usage), dependencies return
None and existing query/body user_id parameters continue working frictionlessly.
When settings.AUTH_ENABLED is True, routes require a valid Bearer JWT (or API key)
and resolve user_id exclusively from the verified credentials.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.db.models import User

_bearer_scheme = HTTPBearer(auto_error=False)


def create_access_token(
    user_id: str,
    email: str | None = None,
    expires_minutes: int = 1440,
) -> str:
    """Create a signed HS256 JWT containing the verified user_id as `sub`."""
    now = datetime.now(UTC)
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "iat": now,
        "exp": now + timedelta(minutes=expires_minutes),
    }
    if email:
        payload["email"] = email
    return str(
        jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    )


def decode_access_token(token: str) -> dict[str, Any]:
    """Decode and validate a signed JWT, returning its claims."""
    decoded = jwt.decode(
        token,
        settings.JWT_SECRET_KEY,
        algorithms=[settings.JWT_ALGORITHM],
    )
    return dict(decoded)


def get_current_user_id(
    request: Request,
    credentials: Annotated[
        HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)
    ],
    db: Annotated[Session, Depends(get_db)],
) -> str | None:
    """
    FastAPI dependency resolving the authenticated user_id when AUTH_ENABLED=True.

    Returns None when AUTH_ENABLED=False so local workflows stay zero-config.
    """
    if not settings.AUTH_ENABLED:
        return None

    api_key_header = request.headers.get("X-API-Key")
    token = credentials.credentials if credentials else None

    if not token and not api_key_header:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Support optional static API key when configured
    if settings.API_KEY and (
        token == settings.API_KEY or api_key_header == settings.API_KEY
    ):
        header_uid = request.headers.get("X-User-Id")
        if header_uid:
            return header_uid
        user = db.query(User).first()
        if user:
            return str(user.id)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="No user initialized for API key",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid API key",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        payload = decode_access_token(token)
    except jwt.PyJWTError as err:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired bearer token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from err

    sub = payload.get("sub") or payload.get("user_id")
    if not sub:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token missing subject claim",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return str(sub)


def resolve_user_id(
    auth_user_id: str | None,
    requested_user_id: str | None = None,
    db: Session | None = None,
) -> str:
    """
    Resolve effective user_id: verified auth_user_id always takes precedence over
    raw request parameters.
    """
    if auth_user_id:
        return auth_user_id
    if requested_user_id:
        return requested_user_id
    if db is not None:
        user = db.query(User).first()
        if user:
            return str(user.id)
    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST, detail="user_id is required"
    )
