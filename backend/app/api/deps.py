"""Request dependencies: authentication, CSRF guard and role checks.

Every route that touches user data depends on `current_user`, and every query filters by `user.id`.
"""
import uuid

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import TokenError, decode_access_token
from app.db.session import get_db
from app.models import User, UserPreference
from app.models.enums import UserRole

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
CSRF_HEADER = "x-greenhire-client"


def _token_from(request: Request) -> tuple[str | None, bool]:
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip(), False
    return request.cookies.get(get_settings().auth_cookie_name), True


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    token, from_cookie = _token_from(request)
    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not signed in")
    # Cookie sessions must prove the request came from our frontend (simple CSRF defence)
    if from_cookie and request.method not in SAFE_METHODS and request.headers.get(CSRF_HEADER) != "1":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Missing client header")
    try:
        claims = decode_access_token(token)
    except TokenError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired or invalid") from exc

    if claims["provider"] == "supabase":
        user = db.scalar(select(User).where(User.external_auth_id == claims["sub"]))
        if user is None and claims.get("email"):
            user = User(email=claims["email"].lower(), auth_provider="supabase", external_auth_id=claims["sub"])
            user.preferences = UserPreference()
            db.add(user)
            db.commit()
    else:
        try:
            user = db.get(User, uuid.UUID(claims["sub"]))
        except ValueError:
            user = None
    if user is None or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Account not found or disabled")
    _apply_admin_emails(db, user)
    return user


def _apply_admin_emails(db: Session, user: User) -> None:
    """Anyone listed in ADMIN_EMAILS is an admin, even if they signed up before the setting was added or changed."""
    if user.role == UserRole.admin:
        return
    if user.email.lower() in {e.lower() for e in get_settings().admin_emails}:
        user.role = UserRole.admin
        db.commit()


def require_admin(user: User = Depends(current_user)) -> User:
    if user.role != UserRole.admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Admin access required")
    return user
