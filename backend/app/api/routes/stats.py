from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import current_user
from app.db.session import get_db
from app.models import User
from app.services import stats

router = APIRouter(prefix="/stats", tags=["dashboard"])


@router.get("/overview")
def overview(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    return stats.overview(db, user.id)


@router.get("/breakdown")
def breakdown(by: Literal[stats.BREAKDOWNS] = Query(...),  # type: ignore[valid-type]
              limit: int = Query(12, ge=3, le=50),
              user: User = Depends(current_user), db: Session = Depends(get_db)) -> list[dict]:
    return stats.breakdown(db, user.id, by, limit)
