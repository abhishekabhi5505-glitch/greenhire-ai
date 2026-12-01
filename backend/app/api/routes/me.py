import shutil
from datetime import UTC, datetime
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.api.deps import current_user
from app.core.config import get_settings
from app.db.session import get_db
from app.models import User, UserPreference
from app.schemas.auth import DeleteAccountIn, PreferencesIn, PreferencesOut, ProfileUpdateIn, UserOut
from app.services.audit import audit

router = APIRouter(prefix="/me", tags=["account"])


def _prefs(db: Session, user: User) -> UserPreference:
    if user.preferences is None:
        user.preferences = UserPreference()
        db.commit()
    return user.preferences


@router.patch("", response_model=UserOut)
def update_me(body: ProfileUpdateIn, request: Request, user: User = Depends(current_user),
              db: Session = Depends(get_db)):
    if body.full_name is not None:
        user.full_name = body.full_name.strip() or None
    if body.ai_processing_consent is not None and body.ai_processing_consent != user.ai_processing_consent:
        user.ai_processing_consent = body.ai_processing_consent
        user.ai_consent_at = datetime.now(UTC) if body.ai_processing_consent else None
        audit(db, "consent.ai_processing", user.id, request, granted=body.ai_processing_consent)
    db.commit()
    return user


@router.get("/preferences", response_model=PreferencesOut)
def get_preferences(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return _prefs(db, user)


@router.patch("/preferences", response_model=PreferencesOut)
def update_preferences(body: PreferencesIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    prefs = _prefs(db, user)
    data = body.model_dump(exclude_none=True)
    for key, value in data.items():
        setattr(prefs, key, value)
    db.commit()
    return prefs


@router.delete("", status_code=204)
def delete_account(body: DeleteAccountIn, request: Request, response: Response,
                   user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Permanently delete the account, every profile and CV row (cascade) and the uploaded files."""
    if body.confirm_email.lower() != user.email.lower():
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Email does not match this account")
    user_dir = Path(get_settings().upload_dir) / str(user.id)
    audit(db, "account.deleted", None, request, deleted_user_id=str(user.id))
    db.delete(user)
    db.commit()
    shutil.rmtree(user_dir, ignore_errors=True)
    response.delete_cookie(get_settings().auth_cookie_name, path="/")
