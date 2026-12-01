from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import current_user
from app.core.config import get_settings
from app.core.rate_limit import limit_auth
from app.core.security import create_access_token, hash_password, verify_password
from app.db.session import get_db
from app.models import User, UserPreference
from app.models.enums import UserRole
from app.schemas.auth import AuthOut, LoginIn, RegisterIn, UserOut
from app.services.audit import audit

router = APIRouter(prefix="/auth", tags=["auth"])
# Precomputed so failed logins for unknown emails take as long as wrong passwords
_DUMMY_HASH = hash_password("timing-equaliser-not-a-real-password-1")


def _set_session(response: Response, token: str) -> None:
    s = get_settings()
    response.set_cookie(s.auth_cookie_name, token, httponly=True, secure=s.is_production, samesite="lax",
                        max_age=s.access_token_minutes * 60, path="/")


@router.post("/register", response_model=AuthOut, status_code=201, dependencies=[Depends(limit_auth)])
def register(body: RegisterIn, request: Request, response: Response, db: Session = Depends(get_db)):
    email = body.email.lower()
    if db.scalar(select(User.id).where(func.lower(User.email) == email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists")
    admins = {e.lower() for e in get_settings().admin_emails}
    user = User(email=email, full_name=body.full_name, password_hash=hash_password(body.password),
                role=UserRole.admin if email in admins else UserRole.user, last_login_at=datetime.now(UTC))
    user.preferences = UserPreference()
    db.add(user)
    db.flush()
    audit(db, "auth.register", user.id, request)
    db.commit()
    token = create_access_token(user.id)
    _set_session(response, token)
    return AuthOut(user=UserOut.model_validate(user), access_token=token)


@router.post("/login", response_model=AuthOut, dependencies=[Depends(limit_auth)])
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(func.lower(User.email) == body.email.lower()))
    ok = verify_password(body.password, user.password_hash if user else _DUMMY_HASH) and user is not None
    if not ok or not user.is_active:
        audit(db, "auth.login_failed", user.id if user else None, request, email=body.email.lower())
        db.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Email or password is incorrect")
    user.last_login_at = datetime.now(UTC)
    audit(db, "auth.login", user.id, request)
    db.commit()
    token = create_access_token(user.id)
    _set_session(response, token)
    return AuthOut(user=UserOut.model_validate(user), access_token=token)


@router.post("/logout", status_code=204)
def logout(response: Response):
    response.delete_cookie(get_settings().auth_cookie_name, path="/")


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(current_user)):
    return user
