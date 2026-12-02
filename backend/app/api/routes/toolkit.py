"""Application toolkit API: CV analyser, ATS checker, drafts, roadmap and document export.

Drafts are stored for the user to edit and download. Nothing here sends an email, a message or an application.
"""
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents import toolkit
from app.agents.runtime import agent_run
from app.api.deps import current_user
from app.api.routes.jobs import _profile
from app.api.routes.profiles import own_profile
from app.core.rate_limit import hit
from app.db.session import get_db
from app.models import (
    Application,
    ApplicationDocument,
    ApplicationEvent,
    CandidateProfile,
    Company,
    CVDocument,
    Job,
    User,
)
from app.models.enums import ParseStatus
from app.services import applications as apps
from app.services import export

router = APIRouter(tags=["toolkit"])
Kind = Literal["tailored_cv", "cover_letter", "recruiter_email", "linkedin_note", "interview_prep"]


class DraftIn(BaseModel):
    kind: Kind
    job_id: uuid.UUID | None = None
    application_id: uuid.UUID | None = None
    profile_id: uuid.UUID | None = None
    use_ai: bool = False


class DocPatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=300)
    content: str | None = Field(default=None, max_length=50000)


def profile_for(db: Session, user: User, profile_id: uuid.UUID | None) -> CandidateProfile:
    p = own_profile(db, user, profile_id) if profile_id else _profile(db, user)
    if p is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Create a profile first")
    return p


def latest_cv(db: Session, user: User, p: CandidateProfile, cv_id: uuid.UUID | None) -> CVDocument | None:
    q = select(CVDocument).where(CVDocument.user_id == user.id, CVDocument.parse_status == ParseStatus.parsed)
    if cv_id:
        cv = db.scalar(q.where(CVDocument.id == cv_id))
        if cv is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "CV not found")
        return cv
    return db.scalar(q.where(CVDocument.profile_id == p.id).order_by(CVDocument.created_at.desc()))


def doc_out(d: ApplicationDocument) -> dict:
    return {"id": str(d.id), "kind": d.kind, "kind_label": toolkit.KINDS.get(d.kind, d.kind), "title": d.title,
            "content": d.content, "generated_by": d.generated_by, "meta": d.meta or {},
            "application_id": str(d.application_id) if d.application_id else None,
            "job_id": str(d.job_id) if d.job_id else None, "profile_id": str(d.profile_id) if d.profile_id else None,
            "created_at": d.created_at, "updated_at": d.updated_at}


def own_doc(db: Session, user: User, doc_id: uuid.UUID) -> ApplicationDocument:
    d = db.scalar(select(ApplicationDocument).where(ApplicationDocument.id == doc_id,
                                                    ApplicationDocument.user_id == user.id))
    if d is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")
    return d


@router.get("/toolkit/cv-analysis")
def cv_analysis(profile_id: uuid.UUID | None = None, cv_id: uuid.UUID | None = None,
                user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    p = profile_for(db, user, profile_id)
    with agent_run(db, "application_toolkit", "api", user.id, {"tool": "cv_analysis", "profile_id": str(p.id)}) as r:
        out = toolkit.cv_analysis(p, latest_cv(db, user, p, cv_id))
        r.items_processed = 1
        r.output_summary = {"passed": out["passed"], "total": out["total"]}
    return out


@router.get("/toolkit/ats-check")
def ats_check(job_id: uuid.UUID, profile_id: uuid.UUID | None = None, cv_id: uuid.UUID | None = None,
              user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    p = profile_for(db, user, profile_id)
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Job not found")
    with agent_run(db, "application_toolkit", "api", user.id,
                   {"tool": "ats_check", "profile_id": str(p.id), "job_id": str(job.id)}) as r:
        out = toolkit.ats_check(p, job, latest_cv(db, user, p, cv_id))
        r.items_processed = 1
        r.output_summary = {"found": out["found"], "total": out["total"]}
    return out


@router.get("/toolkit/roadmap")
def roadmap(profile_id: uuid.UUID | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    p = profile_for(db, user, profile_id)
    with agent_run(db, "career_intelligence", "api", user.id, {"tool": "roadmap", "profile_id": str(p.id)}) as r:
        out = toolkit.roadmap(db, p)
        r.items_processed = out["jobs_considered"]
        r.output_summary = {"skills": [i["skill"] for ph in out["plan"] for i in ph["items"]]}
    return out


@router.post("/toolkit/drafts", status_code=status.HTTP_201_CREATED)
def create_draft(body: DraftIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    hit(f"drafts:{user.id}", 60, 3600)
    application = apps.own(db, user, body.application_id) if body.application_id else None
    job_id = body.job_id or (application.job_id if application else None)
    if job_id is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            "Pick a job from GreenHire. Drafts need the posting to work from.")
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Job not found")
    if application is None:
        application = db.scalar(select(Application).where(Application.user_id == user.id, Application.job_id == job.id))
    p = profile_for(db, user, body.profile_id or (application.profile_id if application else None))
    company = db.get(Company, job.company_id) if job.company_id else None
    with agent_run(db, "application_toolkit", "api", user.id,
                   {"tool": body.kind, "profile_id": str(p.id), "job_id": str(job.id), "use_ai": body.use_ai}) as r:
        out = toolkit.draft(body.kind, p, job, recruiter=application.recruiter_name if application else None,
                            company=company, use_ai=body.use_ai, consent=user.ai_processing_consent)
        doc = ApplicationDocument(user_id=user.id, application_id=application.id if application else None,
                                  job_id=job.id, profile_id=p.id, kind=out["kind"], title=out["title"],
                                  content=out["content"], generated_by=out["generated_by"], meta=out["meta"])
        db.add(doc)
        if application is not None:
            db.add(ApplicationEvent(application_id=application.id, event_type="document",
                                    note=f"{toolkit.KINDS[body.kind]} drafted"))
        r.items_processed = 1
        r.tokens_used = out["tokens"]
        r.warnings = out["meta"]["warnings"]
        r.output_summary = {"kind": body.kind, "generated_by": out["generated_by"]}
        db.flush()
    db.refresh(doc)
    return doc_out(doc)


@router.get("/documents")
def list_documents(application_id: uuid.UUID | None = None, job_id: uuid.UUID | None = None,
                   kind: str | None = None, limit: int = Query(default=50, ge=1, le=200),
                   user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    q = select(ApplicationDocument).where(ApplicationDocument.user_id == user.id)
    if application_id:
        q = q.where(ApplicationDocument.application_id == application_id)
    if job_id:
        q = q.where(ApplicationDocument.job_id == job_id)
    if kind:
        q = q.where(ApplicationDocument.kind == kind)
    rows = db.scalars(q.order_by(ApplicationDocument.created_at.desc()).limit(limit)).all()
    return {"items": [{k: v for k, v in doc_out(d).items() if k != "content"} for d in rows]}


@router.get("/documents/{doc_id}")
def get_document(doc_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    return doc_out(own_doc(db, user, doc_id))


@router.patch("/documents/{doc_id}")
def edit_document(doc_id: uuid.UUID, body: DocPatch, user: User = Depends(current_user),
                  db: Session = Depends(get_db)) -> dict:
    d = own_doc(db, user, doc_id)
    if body.title is not None:
        d.title = body.title.strip()
    if body.content is not None and body.content != d.content:
        d.content = body.content
        d.meta = {**(d.meta or {}), "edited": True}
    db.commit()
    db.refresh(d)
    return doc_out(d)


@router.delete("/documents/{doc_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(doc_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    db.delete(own_doc(db, user, doc_id))
    db.commit()


@router.get("/documents/{doc_id}/export")
def export_document(doc_id: uuid.UUID, format: Literal["docx", "pdf", "txt"] = "docx",
                    user: User = Depends(current_user), db: Session = Depends(get_db)) -> Response:
    d = own_doc(db, user, doc_id)
    text = d.content or ""
    if format == "docx":
        data, mime = export.to_docx(d.title, text), \
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    elif format == "pdf":
        data, mime = export.to_pdf(d.title, text), "application/pdf"
    else:
        data, mime = text.encode(), "text/plain; charset=utf-8"
    return Response(data, media_type=mime, headers={
        "Content-Disposition": f'attachment; filename="{export.filename(d.title, format)}"',
        "Cache-Control": "no-store"})
