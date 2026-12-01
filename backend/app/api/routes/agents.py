import uuid
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents import application, assistant, career, remote, specialist
from app.api.deps import current_user, require_admin
from app.api.routes.profiles import own_profile
from app.core.rate_limit import hit
from app.db.session import get_db
from app.models import AgentRun, Job, User
from app.models.enums import UserRole
from app.services.audit import audit
from app.services.cv_ai import ai_available
from app.services.job_search import open_jobs

router = APIRouter(tags=["agents"])


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=4000)


class ChatIn(BaseModel):
    messages: list[ChatMessage] = Field(min_length=1, max_length=40)
    profile_id: uuid.UUID | None = None


class RunOut(BaseModel):
    model_config = {"from_attributes": True}
    id: uuid.UUID
    agent: str
    trigger: str
    status: str
    started_at: datetime
    finished_at: datetime | None
    items_processed: int
    tokens_used: int
    output_summary: dict
    error: str | None
    warnings: list[str]


def _profile_or_default(db: Session, user: User, profile_id: uuid.UUID | None):
    if profile_id:
        return own_profile(db, user, profile_id)
    p = assistant.load_profile(db, user, None)
    if p is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Create a profile first")
    return p


@router.get("/assistant/status")
def assistant_status(user: User = Depends(current_user)) -> dict:
    return {"ai_configured": ai_available(), "ai_consent": user.ai_processing_consent}


@router.post("/assistant/chat")
def chat(body: ChatIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    if body.messages[-1].role != "user":
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "The last message must be from the user")
    if body.profile_id:
        own_profile(db, user, body.profile_id)
    hit(f"chat:{user.id}", 60, 3600)
    return assistant.chat(db, user, [m.model_dump() for m in body.messages], body.profile_id)


@router.get("/agents/skill-gaps")
def skill_gaps(profile_id: uuid.UUID | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return career.run_skill_gaps(db, _profile_or_default(db, user, profile_id), user.id)


@router.get("/agents/job-fit/{job_id}")
def job_fit(job_id: uuid.UUID, profile_id: uuid.UUID | None = None, user: User = Depends(current_user),
            db: Session = Depends(get_db)):
    job = db.scalar(select(Job).where(Job.id == job_id, open_jobs()))
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Job not found")
    return application.run_job_fit(db, _profile_or_default(db, user, profile_id), job, user.id)


@router.get("/agents/runs", response_model=list[RunOut])
def runs(all_users: bool = False, agent: str | None = None, limit: int = 50, user: User = Depends(current_user),
         db: Session = Depends(get_db)):
    q = select(AgentRun)
    if not (all_users and user.role == UserRole.admin):
        q = q.where(AgentRun.user_id == user.id)
    if agent:
        q = q.where(AgentRun.agent == agent)
    return db.scalars(q.order_by(AgentRun.started_at.desc()).limit(max(1, min(limit, 200)))).all()


@router.post("/agents/{name}/run")
def run_agent(name: Literal["specialist", "remote"], request: Request, admin: User = Depends(require_admin),
              db: Session = Depends(get_db)) -> dict:
    """Re-tag every stored job. Connectors call these per batch from Phase 6; this is the manual trigger."""
    out = (specialist if name == "specialist" else remote).run(db, "manual", admin.id)
    audit(db, f"agent.{name}.run", admin.id, request, entity_type="agent_run", entity_id=out["run_id"])
    db.commit()
    return out
