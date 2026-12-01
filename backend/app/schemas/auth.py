import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

WEIGHT_KEYS = ("technical_skills", "experience", "education", "industry", "location", "seniority")


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)
    full_name: str | None = Field(default=None, max_length=200)

    @field_validator("password")
    @classmethod
    def strong_enough(cls, v: str) -> str:
        if v.isdigit() or v.isalpha() or v.lower() == v and not any(c.isdigit() for c in v):
            raise ValueError("Use at least 10 characters with a mix of letters and numbers or symbols")
        return v

    @field_validator("full_name")
    @classmethod
    def strip_name(cls, v: str | None) -> str | None:
        return v.strip() or None if v else v


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(max_length=128)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    email: str
    full_name: str | None
    role: str
    auth_provider: str
    ai_processing_consent: bool
    ai_consent_at: datetime | None
    created_at: datetime


class AuthOut(BaseModel):
    user: UserOut
    access_token: str
    token_type: str = "bearer"


class Weights(BaseModel):
    technical_skills: int = Field(ge=0, le=100)
    experience: int = Field(ge=0, le=100)
    education: int = Field(ge=0, le=100)
    industry: int = Field(ge=0, le=100)
    location: int = Field(ge=0, le=100)
    seniority: int = Field(ge=0, le=100)

    @model_validator(mode="after")
    def sums_to_100(self):
        total = sum(getattr(self, k) for k in WEIGHT_KEYS)
        if total != 100:
            raise ValueError(f"Weights must add up to 100 (currently {total})")
        return self


class PreferencesOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    theme: str
    timezone: str
    scoring_weights: dict
    notify_email: bool
    notify_in_app: bool
    min_match_for_alert: int
    default_filters: dict
    active_profile_id: uuid.UUID | None


class PreferencesIn(BaseModel):
    theme: str | None = Field(default=None, pattern="^(light|dark|system)$")
    timezone: str | None = Field(default=None, max_length=64)
    scoring_weights: Weights | None = None
    notify_email: bool | None = None
    notify_in_app: bool | None = None
    min_match_for_alert: int | None = Field(default=None, ge=0, le=100)
    default_filters: dict | None = None


class ProfileUpdateIn(BaseModel):
    full_name: str | None = Field(default=None, max_length=200)
    ai_processing_consent: bool | None = None


class DeleteAccountIn(BaseModel):
    confirm_email: EmailStr
