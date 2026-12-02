"""Application tracker: one card per job the user is pursuing, moved through stages on a Kanban board.

Every change that matters later (stage moves, notes, follow-up dates, documents) is written to
application_events, so the card keeps its own history. Nothing here applies to a job or contacts anyone:
the tracker only records what the user did.
"""
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models import Application, ApplicationEvent, Job, User
from app.models.enums import ApplicationStage

S = ApplicationStage
STAGES: list[ApplicationStage] = list(ApplicationStage)
STAGE_LABEL = {
    S.interested: "Interested", S.saved: "Saved", S.applied: "Applied", S.recruiter_contacted: "Recruiter contacted",
    S.assessment: "Assessment", S.interview_scheduled: "Interview scheduled",
    S.interview_completed: "Interview completed", S.offer_received: "Offer received", S.rejected: "Rejected",
    S.withdrawn: "Withdrawn",
}
CLOSED_STAGES = (S.offer_received, S.rejected, S.withdrawn)
FOLLOW_UP_AFTER = timedelta(days=7)
EDITABLE = ("notes", "recruiter_name", "recruiter_email", "recruiter_linkedin", "interview_feedback", "outcome",
            "job_url", "job_title", "company_name")


def own(db: Session, user: User, app_id: uuid.UUID) -> Application:
    a = db.scalar(select(Application).options(selectinload(Application.events), selectinload(Application.documents))
                  .where(Application.id == app_id, Application.user_id == user.id))
    if a is None:  # 404 for other users' ids too
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Application not found")
    return a


def log(a: Application, kind: str, note: str | None = None, frm: str | None = None, to: str | None = None) -> None:
    a.events.append(ApplicationEvent(event_type=kind, note=note, from_stage=frm, to_stage=to,
                                     created_at=datetime.now(UTC)))


def _next_position(db: Session, user_id, stage: ApplicationStage) -> int:
    top = db.scalar(select(func.max(Application.board_position))
                    .where(Application.user_id == user_id, Application.stage == stage))
    return (top or 0) + 1 if top is not None else 0


def create(db: Session, user: User, *, job_id: uuid.UUID | None = None, job_title: str | None = None,
           company_name: str | None = None, job_url: str | None = None, stage: ApplicationStage = S.interested,
           profile_id: uuid.UUID | None = None, notes: str | None = None) -> tuple[Application, bool]:
    """Returns (application, created). A job already on the board returns the existing card."""
    job = None
    if job_id:
        job = db.get(Job, job_id)
        if job is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Job not found")
        existing = db.scalar(select(Application).where(Application.user_id == user.id, Application.job_id == job_id))
        if existing:
            return own(db, user, existing.id), False
        job_title, company_name = job.title, job.company_name
        job_url = job.apply_url or job.source_url
    if not (job_title and job_title.strip() and company_name and company_name.strip()):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "A job title and a company are needed")
    now = datetime.now(UTC)
    a = Application(user_id=user.id, job_id=job.id if job else None, profile_id=profile_id,
                    job_title=job_title.strip()[:400], company_name=company_name.strip()[:300],
                    job_url=(job_url or None) and job_url[:1500], stage=stage, notes=notes,
                    board_position=_next_position(db, user.id, stage), events=[], documents=[])
    if stage is S.applied:
        a.applied_at = now
        a.follow_up_at = now + FOLLOW_UP_AFTER
    db.add(a)
    log(a, "created", "Added from a GreenHire job" if job else "Added by hand", to=stage.value)
    db.flush()
    return a, True


def move(db: Session, a: Application, stage: ApplicationStage, position: int | None = None) -> Application:
    """Move a card to a stage (and a position in that column), renumbering the column."""
    now = datetime.now(UTC)
    old = a.stage
    column = list(db.scalars(select(Application).where(Application.user_id == a.user_id, Application.stage == stage,
                                                       Application.id != a.id)
                             .order_by(Application.board_position, Application.created_at)))
    pos = len(column) if position is None else max(0, min(position, len(column)))
    column.insert(pos, a)
    for i, card in enumerate(column):
        card.board_position = i
    if old is not stage:
        a.stage = stage
        log(a, "stage_change", None, old.value, stage.value)
        if stage is S.applied and a.applied_at is None:
            a.applied_at = now
            if a.follow_up_at is None:
                a.follow_up_at = now + FOLLOW_UP_AFTER
                log(a, "follow_up", f"Follow-up reminder set for {a.follow_up_at.date().isoformat()} "
                                    "(7 days after applying). Change it any time.")
        if stage in CLOSED_STAGES and a.follow_up_at and a.follow_up_at > now:
            a.follow_up_at = None
            log(a, "follow_up", "Follow-up reminder cleared because the application is closed")
    db.flush()
    return a


def update(a: Application, fields: dict) -> Application:
    for k, v in fields.items():
        if k == "follow_up_at":
            if v != a.follow_up_at:
                a.follow_up_at = v
                log(a, "follow_up", f"Follow-up set for {v.date().isoformat()}" if v else "Follow-up reminder removed")
        elif k == "applied_at":
            a.applied_at = v
        elif k in EDITABLE:
            if k in ("job_title", "company_name") and not (v and str(v).strip()):
                raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"{k.replace('_', ' ')} cannot be empty")
            if k == "interview_feedback" and v and v != a.interview_feedback:
                log(a, "note", "Interview feedback updated")
            setattr(a, k, v.strip() if isinstance(v, str) else v)
    return a


def add_note(a: Application, text: str) -> ApplicationEvent:
    log(a, "note", text.strip())
    return a.events[-1]


def board(db: Session, user: User) -> dict:
    apps = list(db.scalars(select(Application).where(Application.user_id == user.id)
                           .order_by(Application.board_position, Application.created_at)))
    job_ids = [a.job_id for a in apps if a.job_id]
    jobs = {j.id: j for j in db.scalars(select(Job).where(Job.id.in_(job_ids)))} if job_ids else {}
    now = datetime.now(UTC)
    columns = []
    for s in STAGES:
        cards = [card(a, jobs.get(a.job_id), now) for a in apps if a.stage is s]
        columns.append({"stage": s.value, "label": STAGE_LABEL[s], "closed": s in CLOSED_STAGES, "cards": cards})
    due = sum(1 for a in apps if a.follow_up_at and a.follow_up_at <= now and a.stage not in CLOSED_STAGES)
    return {"columns": columns, "total": len(apps), "follow_ups_due": due}


def card(a: Application, job: Job | None, now: datetime | None = None) -> dict:
    now = now or datetime.now(UTC)
    return {
        "id": str(a.id), "job_id": str(a.job_id) if a.job_id else None, "job_title": a.job_title,
        "company_name": a.company_name, "job_url": a.job_url, "stage": a.stage.value,
        "stage_label": STAGE_LABEL[a.stage], "position": a.board_position, "applied_at": a.applied_at,
        "follow_up_at": a.follow_up_at,
        "follow_up_due": bool(a.follow_up_at and a.follow_up_at <= now and a.stage not in CLOSED_STAGES),
        "job_status": job.verification_status.value if job else None,
        "deadline": job.deadline_at.date().isoformat() if job and job.deadline_at else None,
        "updated_at": a.updated_at,
    }
