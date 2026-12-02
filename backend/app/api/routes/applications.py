"""Application tracker (Kanban) API. Records what the user did; never applies or contacts anyone."""
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, Request, Response, status
from pydantic import BaseModel, EmailStr, Field, HttpUrl
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import current_user
from app.db.session import get_db
from app.models import Application, Company, Job, Recruiter, User
from app.models.enums import ApplicationStage
from app.services import applications as svc
from app.services.audit import audit

router = APIRouter(tags=["applications"])


class ApplicationIn(BaseModel):
    job_id: uuid.UUID | None = None
    job_title: str | None = Field(default=None, max_length=400)
    company_name: str | None = Field(default=None, max_length=300)
    job_url: HttpUrl | None = None
    stage: ApplicationStage = ApplicationStage.interested
    profile_id: uuid.UUID | None = None
    notes: str | None = Field(default=None, max_length=5000)


class ApplicationPatch(BaseModel):
    job_title: str | None = Field(default=None, max_length=400)
    company_name: str | None = Field(default=None, max_length=300)
    job_url: HttpUrl | None = None
    notes: str | None = Field(default=None, max_length=10000)
    recruiter_name: str | None = Field(default=None, max_length=200)
    recruiter_email: EmailStr | None = None
    recruiter_linkedin: HttpUrl | None = None
    interview_feedback: str | None = Field(default=None, max_length=10000)
    outcome: str | None = Field(default=None, max_length=60)
    follow_up_at: datetime | None = None
    applied_at: datetime | None = None


class MoveIn(BaseModel):
    stage: ApplicationStage
    position: int | None = Field(default=None, ge=0, le=10000)


class NoteIn(BaseModel):
    text: str = Field(min_length=1, max_length=5000)


def _event(e) -> dict:
    return {"id": str(e.id), "type": e.event_type, "from_stage": e.from_stage, "to_stage": e.to_stage,
            "note": e.note, "created_at": e.created_at}


def _doc(d) -> dict:
    return {"id": str(d.id), "kind": d.kind, "title": d.title, "generated_by": d.generated_by,
            "created_at": d.created_at, "updated_at": d.updated_at, "edited": bool((d.meta or {}).get("edited"))}


def detail(db: Session, a: Application) -> dict:
    job = db.get(Job, a.job_id) if a.job_id else None
    contacts = []
    if job and job.company_id:
        for r in db.scalars(select(Recruiter).where(Recruiter.company_id == job.company_id).order_by(Recruiter.name)):
            contacts.append({"id": str(r.id), "name": r.name, "designation": r.designation, "work_email": r.work_email,
                             "linkedin_url": r.linkedin_url, "source_url": r.source_url,
                             "verification": r.verification.value})
    company = db.get(Company, job.company_id) if job and job.company_id else None
    return {**svc.card(a, job), "notes": a.notes, "recruiter_name": a.recruiter_name,
            "recruiter_email": a.recruiter_email, "recruiter_linkedin": a.recruiter_linkedin,
            "interview_feedback": a.interview_feedback, "outcome": a.outcome,
            "profile_id": str(a.profile_id) if a.profile_id else None, "created_at": a.created_at,
            "company_id": str(company.id) if company else None,
            "events": [_event(e) for e in sorted(a.events, key=lambda e: e.created_at, reverse=True)],
            "documents": [_doc(d) for d in sorted(a.documents, key=lambda d: d.created_at, reverse=True)],
            "published_contacts": contacts,
            "stages": [{"value": s.value, "label": svc.STAGE_LABEL[s]} for s in svc.STAGES]}


@router.get("/applications")
def board(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    return svc.board(db, user)


@router.get("/applications/by-job/{job_id}")
def by_job(job_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    a = db.scalar(select(Application).where(Application.user_id == user.id, Application.job_id == job_id))
    return {"application": svc.card(a, db.get(Job, job_id)) if a else None}


@router.post("/applications", status_code=status.HTTP_201_CREATED)
def create(body: ApplicationIn, response: Response, user: User = Depends(current_user),
           db: Session = Depends(get_db)) -> dict:
    if body.profile_id:
        from app.api.routes.profiles import own_profile
        own_profile(db, user, body.profile_id)
    a, created = svc.create(db, user, job_id=body.job_id, job_title=body.job_title, company_name=body.company_name,
                            job_url=str(body.job_url) if body.job_url else None, stage=body.stage,
                            profile_id=body.profile_id, notes=body.notes)
    db.commit()
    if not created:
        response.status_code = status.HTTP_200_OK
    return detail(db, svc.own(db, user, a.id))


@router.get("/applications/{app_id}")
def get_one(app_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    return detail(db, svc.own(db, user, app_id))


@router.patch("/applications/{app_id}")
def patch(app_id: uuid.UUID, body: ApplicationPatch, user: User = Depends(current_user),
          db: Session = Depends(get_db)) -> dict:
    a = svc.own(db, user, app_id)
    fields = body.model_dump(exclude_unset=True)
    for k in ("job_url", "recruiter_linkedin"):
        if fields.get(k) is not None:
            fields[k] = str(fields[k])
    svc.update(a, fields)
    db.commit()
    return detail(db, svc.own(db, user, app_id))


@router.post("/applications/{app_id}/move")
def move(app_id: uuid.UUID, body: MoveIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    a = svc.own(db, user, app_id)
    svc.move(db, a, body.stage, body.position)
    db.commit()
    return svc.board(db, user)


@router.post("/applications/{app_id}/notes", status_code=status.HTTP_201_CREATED)
def add_note(app_id: uuid.UUID, body: NoteIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    a = svc.own(db, user, app_id)
    svc.add_note(a, body.text)
    db.commit()
    return detail(db, svc.own(db, user, app_id))


@router.delete("/applications/{app_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete(app_id: uuid.UUID, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    a = svc.own(db, user, app_id)
    audit(db, "application.delete", user.id, request, application_id=str(a.id), job_title=a.job_title)
    db.delete(a)
    db.commit()
