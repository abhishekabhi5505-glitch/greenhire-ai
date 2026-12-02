import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin
from app.models.enums import ContactVerification


class Company(TimestampMixin, Base):
    __tablename__ = "companies"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(300))
    normalized_name: Mapped[str] = mapped_column(String(300), unique=True, index=True)
    org_type: Mapped[str | None] = mapped_column(String(40))  # company | startup | ngo | multilateral | research
    country: Mapped[str | None] = mapped_column(String(100))
    sector: Mapped[str | None] = mapped_column(String(120))
    website: Mapped[str | None] = mapped_column(String(500))
    domain: Mapped[str | None] = mapped_column(String(255), index=True)
    careers_url: Mapped[str | None] = mapped_column(String(800))
    linkedin_url: Mapped[str | None] = mapped_column(String(500))
    logo_url: Mapped[str | None] = mapped_column(String(800))
    description: Mapped[str | None] = mapped_column(Text)
    activities: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    categories: Mapped[list[str]] = mapped_column(ARRAY(String(40)), default=list)  # GreenHire's sector tags
    # Where each researched fact came from: {website_verified, website_checked_at, description_source,
    # careers_source, ats_source, errors: [...]}. A fact without a source is not shown.
    research: Mapped[dict] = mapped_column(JSONB, default=dict)
    # Only documented claims: [{claim, source_url, retrieved_at}]
    portfolio_evidence: Mapped[list] = mapped_column(JSONB, default=list)
    ats_type: Mapped[str | None] = mapped_column(String(20))  # greenhouse | lever | ashby
    ats_slug: Mapped[str | None] = mapped_column(String(120))
    is_seed: Mapped[bool] = mapped_column(Boolean, default=False)  # came from the curated watch list
    discovered_via: Mapped[str | None] = mapped_column(String(60))
    last_researched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    jobs: Mapped[list["Job"]] = relationship(back_populates="company")  # noqa: F821
    recruiters: Mapped[list["Recruiter"]] = relationship(back_populates="company", cascade="all, delete-orphan")


class Recruiter(TimestampMixin, Base):
    """Publicly listed professional contacts. Never guessed; source_url is mandatory."""
    __tablename__ = "recruiters"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    designation: Mapped[str | None] = mapped_column(String(200))
    work_email: Mapped[str | None] = mapped_column(String(320))
    linkedin_url: Mapped[str | None] = mapped_column(String(500))
    source_url: Mapped[str] = mapped_column(String(1000))
    verification: Mapped[ContactVerification] = mapped_column(
        Enum(ContactVerification, name="contact_verification"), default=ContactVerification.unverified)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    notes: Mapped[str | None] = mapped_column(Text)

    company: Mapped[Company] = relationship(back_populates="recruiters")


class Contact(TimestampMixin, Base):
    """A user's private outreach record for a recruiter (their own CRM)."""
    __tablename__ = "contacts"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    recruiter_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("recruiters.id", ondelete="SET NULL"))
    name: Mapped[str] = mapped_column(String(200))
    company_name: Mapped[str | None] = mapped_column(String(300))
    email: Mapped[str | None] = mapped_column(String(320))
    linkedin_url: Mapped[str | None] = mapped_column(String(500))
    status: Mapped[str] = mapped_column(String(30), default="not_contacted")
    last_contacted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    notes: Mapped[str | None] = mapped_column(Text)
