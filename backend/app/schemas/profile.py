import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


class EducationItem(BaseModel):
    degree: str = Field(max_length=300)
    institution: str | None = Field(default=None, max_length=300)
    status: str | None = Field(default=None, pattern="^(completed|in_progress)$")
    year: str | None = Field(default=None, max_length=20)


class ExperienceItem(BaseModel):
    title: str | None = Field(default=None, max_length=300)
    organization: str | None = Field(default=None, max_length=300)
    project: str | None = Field(default=None, max_length=300)
    location: str | None = Field(default=None, max_length=200)
    start: str | None = Field(default=None, max_length=10)
    end: str | None = Field(default=None, max_length=10)
    current: bool = False
    highlights: list[str] = Field(default_factory=list, max_length=40)


class NamedItem(BaseModel):
    name: str = Field(max_length=300)
    issuer: str | None = Field(default=None, max_length=200)
    year: str | None = Field(default=None, max_length=20)


class SkillOut(BaseModel):
    name: str
    category: str | None
    source: str
    evidence: str | None


class SkillIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)


def _clean_list(v: list[str] | None) -> list[str] | None:
    if v is None:
        return v
    return list(dict.fromkeys(s.strip()[:200] for s in v if s and s.strip()))[:100]


class ProfileIn(BaseModel):
    label: str | None = Field(default=None, max_length=120)
    full_name: str | None = Field(default=None, max_length=200)
    headline: str | None = Field(default=None, max_length=300)
    summary: str | None = Field(default=None, max_length=5000)
    location: str | None = Field(default=None, max_length=200)
    country_code: str | None = Field(default=None, pattern="^[A-Z]{2}$")
    years_experience: float | None = Field(default=None, ge=0, le=60)
    education: list[EducationItem] | None = Field(default=None, max_length=20)
    experience: list[ExperienceItem] | None = Field(default=None, max_length=40)
    certifications: list[NamedItem] | None = Field(default=None, max_length=50)
    projects: list[NamedItem] | None = Field(default=None, max_length=50)
    tools: list[str] | None = None
    achievements: list[str] | None = None
    interests: list[str] | None = None
    target_roles: list[str] | None = None
    work_preferences: dict | None = None
    skills: list[SkillIn] | None = Field(default=None, max_length=200)
    is_default: bool | None = None

    _lists = field_validator("tools", "achievements", "interests", "target_roles")(_clean_list)


class ProfileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    label: str
    full_name: str | None
    headline: str | None
    summary: str | None
    location: str | None
    country_code: str | None
    years_experience: float | None
    education: list
    experience: list
    certifications: list
    projects: list
    tools: list[str]
    achievements: list[str]
    interests: list[str]
    target_roles: list[str]
    work_preferences: dict
    is_default: bool
    is_demo: bool
    skills: list[SkillOut] = []
    created_at: datetime
    updated_at: datetime


class CVOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    profile_id: uuid.UUID | None
    original_filename: str
    mime_type: str
    size_bytes: int
    parse_status: str
    parse_method: str | None
    parse_error: str | None
    parsed_at: datetime | None
    created_at: datetime


class CVDetail(CVOut):
    parsed_data: dict
    text_preview: str | None = None


class ApplyCVIn(BaseModel):
    profile_id: uuid.UUID | None = None  # None = create a new profile
    overwrite: bool = False
