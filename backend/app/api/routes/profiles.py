import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import current_user
from app.core.config import get_settings
from app.core.rate_limit import hit
from app.db.session import get_db
from app.models import CandidateProfile, CVDocument, ProfileSkill, User
from app.schemas.profile import ApplyCVIn, CVDetail, CVOut, ProfileIn, ProfileOut, SkillOut
from app.services import cv_files, profiles
from app.services.audit import audit

router = APIRouter(tags=["profiles"])
MAX_PROFILES = 10
MAX_CVS = 30


def _profile_out(p: CandidateProfile) -> ProfileOut:
    fields = {f: getattr(p, f) for f in ProfileOut.model_fields if f != "skills"}
    skills = [SkillOut(name=ps.skill.name, category=ps.skill.category, source=ps.source, evidence=ps.evidence)
              for ps in sorted(p.skills, key=lambda s: s.skill.name.lower())]
    return ProfileOut(**fields, skills=skills)


def own_profile(db: Session, user: User, profile_id: uuid.UUID) -> CandidateProfile:
    p = db.scalar(select(CandidateProfile).options(selectinload(CandidateProfile.skills).selectinload(ProfileSkill.skill))
                  .where(CandidateProfile.id == profile_id, CandidateProfile.user_id == user.id))
    if p is None:  # 404 for other users' ids too, so ids can't be probed
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Profile not found")
    return p


def own_cv(db: Session, user: User, cv_id: uuid.UUID) -> CVDocument:
    cv = db.scalar(select(CVDocument).where(CVDocument.id == cv_id, CVDocument.user_id == user.id))
    if cv is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "CV not found")
    return cv


def _make_default(db: Session, user: User, p: CandidateProfile) -> None:
    for other in db.scalars(select(CandidateProfile).where(CandidateProfile.user_id == user.id)):
        other.is_default = other.id == p.id
    if user.preferences:
        user.preferences.active_profile_id = p.id


# ---------------- Profiles ----------------

@router.get("/profiles", response_model=list[ProfileOut])
def list_profiles(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(CandidateProfile).options(selectinload(CandidateProfile.skills)
                                                       .selectinload(ProfileSkill.skill))
                      .where(CandidateProfile.user_id == user.id)
                      .order_by(CandidateProfile.is_default.desc(), CandidateProfile.created_at)).all()
    return [_profile_out(p) for p in rows]


def _count_profiles(db, user):
    return len(db.scalars(select(CandidateProfile.id).where(CandidateProfile.user_id == user.id)).all())


@router.post("/profiles", response_model=ProfileOut, status_code=201)
def create_profile(body: ProfileIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if _count_profiles(db, user) >= MAX_PROFILES:
        raise HTTPException(status.HTTP_409_CONFLICT, f"You can have up to {MAX_PROFILES} profiles")
    p = CandidateProfile(user_id=user.id, label=body.label or "My profile")
    db.add(p)
    db.flush()
    return update_profile(p.id, body, user, db)


@router.post("/profiles/demo", response_model=ProfileOut, status_code=201)
def create_demo(user: User = Depends(current_user), db: Session = Depends(get_db)):
    if _count_profiles(db, user) >= MAX_PROFILES:
        raise HTTPException(status.HTTP_409_CONFLICT, f"You can have up to {MAX_PROFILES} profiles")
    p = profiles.create_demo_profile(db, user)
    return _profile_out(own_profile(db, user, p.id))


@router.get("/profiles/{profile_id}", response_model=ProfileOut)
def get_profile(profile_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return _profile_out(own_profile(db, user, profile_id))


@router.patch("/profiles/{profile_id}", response_model=ProfileOut)
def update_profile(profile_id: uuid.UUID, body: ProfileIn, user: User = Depends(current_user),
                   db: Session = Depends(get_db)):
    p = own_profile(db, user, profile_id)
    data = body.model_dump(exclude_unset=True)
    skills = data.pop("skills", None)
    make_default = data.pop("is_default", None)
    list_fields = {"education", "experience", "certifications", "projects", "tools", "achievements", "interests",
                   "target_roles"}
    for key, value in data.items():
        if key == "label" and not value:
            continue
        if key in list_fields and value is None:
            value = []
        if key == "work_preferences" and value is None:
            value = {}
        setattr(p, key, value)
    if skills is not None:
        profiles.set_skills(db, p, [{"name": s["name"]} for s in skills], source="manual", replace=True)
    if make_default or (make_default is None and _count_profiles(db, user) == 1):
        _make_default(db, user, p)
    db.commit()
    return _profile_out(own_profile(db, user, profile_id))


@router.delete("/profiles/{profile_id}", status_code=204)
def delete_profile(profile_id: uuid.UUID, request: Request, user: User = Depends(current_user),
                   db: Session = Depends(get_db)):
    p = own_profile(db, user, profile_id)
    was_default = p.is_default
    db.delete(p)
    db.flush()
    if was_default:
        nxt = db.scalar(select(CandidateProfile).where(CandidateProfile.user_id == user.id)
                        .order_by(CandidateProfile.created_at))
        if nxt:
            _make_default(db, user, nxt)
    audit(db, "profile.deleted", user.id, request, entity_type="profile", entity_id=str(profile_id))
    db.commit()


# ---------------- CVs ----------------

@router.post("/cvs", response_model=CVDetail, status_code=201)
async def upload_cv(request: Request, file: UploadFile = File(...), profile_id: uuid.UUID | None = Form(None),
                    user: User = Depends(current_user), db: Session = Depends(get_db)):
    hit(f"upload:{user.id}", 20, 3600)
    if len(db.scalars(select(CVDocument.id).where(CVDocument.user_id == user.id)).all()) >= MAX_CVS:
        raise HTTPException(status.HTTP_409_CONFLICT, f"You can store up to {MAX_CVS} CVs. Delete one first.")
    if profile_id:
        own_profile(db, user, profile_id)
    limit = get_settings().max_upload_mb * 1024 * 1024
    data = await file.read(limit + 1)
    try:
        stored = cv_files.store(user.id, file.filename or "cv", data)
    except cv_files.CVFileError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    cv = CVDocument(user_id=user.id, profile_id=profile_id, original_filename=cv_files.safe_filename(file.filename),
                    mime_type=stored.mime, size_bytes=stored.size, sha256=stored.sha256,
                    storage_path=str(stored.path),
                    file_data=data if cv_files.in_database(str(stored.path)) else None)
    db.add(cv)
    audit(db, "cv.uploaded", user.id, request, entity_type="cv", size=stored.size, type=stored.ext)
    db.commit()
    profiles.parse_cv(db, cv, user)
    return _cv_detail(cv)


def _cv_detail(cv: CVDocument) -> CVDetail:
    out = CVDetail.model_validate(cv)
    out.parse_status = cv.parse_status.value
    out.text_preview = (cv.parsed_text or "")[:4000] or None
    return out


@router.get("/cvs", response_model=list[CVOut])
def list_cvs(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(CVDocument).where(CVDocument.user_id == user.id)
                      .order_by(CVDocument.created_at.desc())).all()
    out = []
    for cv in rows:
        o = CVOut.model_validate(cv)
        o.parse_status = cv.parse_status.value
        out.append(o)
    return out


@router.get("/cvs/{cv_id}", response_model=CVDetail)
def get_cv(cv_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return _cv_detail(own_cv(db, user, cv_id))


@router.post("/cvs/{cv_id}/reparse", response_model=CVDetail)
def reparse_cv(cv_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    cv = own_cv(db, user, cv_id)
    profiles.parse_cv(db, cv, user)
    return _cv_detail(cv)


@router.post("/cvs/{cv_id}/apply", response_model=ProfileOut)
def apply_cv(cv_id: uuid.UUID, body: ApplyCVIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    cv = own_cv(db, user, cv_id)
    if cv.parse_status.value != "parsed":
        raise HTTPException(status.HTTP_409_CONFLICT, "This CV has not been parsed successfully")
    if body.profile_id:
        p = own_profile(db, user, body.profile_id)
    else:
        if _count_profiles(db, user) >= MAX_PROFILES:
            raise HTTPException(status.HTTP_409_CONFLICT, f"You can have up to {MAX_PROFILES} profiles")
        p = CandidateProfile(user_id=user.id, label=f"From {cv.original_filename}"[:120])
        db.add(p)
        db.flush()
        if _count_profiles(db, user) == 1:
            _make_default(db, user, p)
    profiles.apply_cv(db, p, cv, overwrite=body.overwrite)
    return _profile_out(own_profile(db, user, p.id))


@router.delete("/cvs/{cv_id}", status_code=204)
def delete_cv(cv_id: uuid.UUID, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    cv = own_cv(db, user, cv_id)
    path = cv.storage_path
    db.delete(cv)
    audit(db, "cv.deleted", user.id, request, entity_type="cv", entity_id=str(cv_id))
    db.commit()
    cv_files.delete_file(path)
