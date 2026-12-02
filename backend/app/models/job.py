import uuid
from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin
from app.models.enums import (
    EmploymentType,
    ExperienceLevel,
    RemoteScope,
    SalaryPeriod,
    SalarySource,
    SourceKind,
    SourceStatus,
    VerificationStatus,
    WorkArrangement,
)
from app.models.profile import EMBEDDING_DIM


def _enum(e, name):
    return Enum(e, name=name, values_callable=lambda x: [m.value for m in x])


class JobSource(TimestampMixin, Base):
    """Registry of every job source and its honest integration status."""
    __tablename__ = "job_sources"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    key: Mapped[str] = mapped_column(String(60), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    kind: Mapped[SourceKind] = mapped_column(_enum(SourceKind, "source_kind"))
    region: Mapped[str] = mapped_column(String(30), default="global")  # global | india | org
    homepage_url: Mapped[str | None] = mapped_column(String(500))
    status: Mapped[SourceStatus] = mapped_column(_enum(SourceStatus, "source_status"),
                                                 default=SourceStatus.unavailable)
    status_reason: Mapped[str | None] = mapped_column(Text)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    requires_credentials: Mapped[bool] = mapped_column(Boolean, default=False)
    credential_env_vars: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    access_method: Mapped[str | None] = mapped_column(Text)  # official API / RSS / ATS API / search provider
    terms_notes: Mapped[str | None] = mapped_column(Text)
    rate_limit_per_minute: Mapped[int] = mapped_column(Integer, default=30)
    config: Mapped[dict] = mapped_column(JSONB, default=dict)  # e.g. ATS board slugs
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)
    last_error_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    consecutive_failures: Mapped[int] = mapped_column(Integer, default=0)
    jobs_found_total: Mapped[int] = mapped_column(Integer, default=0)


class Job(TimestampMixin, Base):
    __tablename__ = "jobs"
    __table_args__ = (
        UniqueConstraint("source_id", "external_id", name="uq_jobs_source_external"),
        Index("ix_jobs_posted_at", "posted_at"),
        Index("ix_jobs_status_arr", "verification_status", "work_arrangement"),
        Index("ix_jobs_categories", "categories", postgresql_using="gin"),
        Index("ix_jobs_countries", "country_codes", postgresql_using="gin"),
        Index("ix_jobs_fts", text("to_tsvector('english', coalesce(title,'') || ' ' || coalesce(company_name,'') "
                                  "|| ' ' || coalesce(description,''))"), postgresql_using="gin"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("job_sources.id", ondelete="RESTRICT"), index=True)
    company_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("companies.id", ondelete="SET NULL"),
                                                         index=True)
    external_id: Mapped[str] = mapped_column(String(255))
    title: Mapped[str] = mapped_column(String(400))
    normalized_title: Mapped[str] = mapped_column(String(400), index=True)
    company_name: Mapped[str] = mapped_column(String(300))
    normalized_company: Mapped[str | None] = mapped_column(String(300), index=True)  # for cross-source dedupe
    company_logo_url: Mapped[str | None] = mapped_column(String(800))
    location_raw: Mapped[str | None] = mapped_column(String(500))
    country_codes: Mapped[list[str]] = mapped_column(ARRAY(String(2)), default=list)
    work_arrangement: Mapped[WorkArrangement] = mapped_column(_enum(WorkArrangement, "work_arrangement"),
                                                              default=WorkArrangement.unknown)
    remote_scope: Mapped[RemoteScope] = mapped_column(_enum(RemoteScope, "remote_scope"),
                                                      default=RemoteScope.unknown)
    eligible_countries: Mapped[list[str]] = mapped_column(ARRAY(String(2)), default=list)
    eligible_regions: Mapped[list[str]] = mapped_column(ARRAY(String(30)), default=list)
    india_eligible: Mapped[bool | None] = mapped_column(Boolean)  # None = cannot tell from the posting
    eligibility_evidence: Mapped[str | None] = mapped_column(Text)
    employment_type: Mapped[EmploymentType] = mapped_column(_enum(EmploymentType, "employment_type"),
                                                            default=EmploymentType.unknown)
    experience_level: Mapped[ExperienceLevel] = mapped_column(_enum(ExperienceLevel, "experience_level"),
                                                              default=ExperienceLevel.unknown)
    experience_min_years: Mapped[float | None] = mapped_column(Float)
    salary_min: Mapped[float | None] = mapped_column(Numeric(14, 2))
    salary_max: Mapped[float | None] = mapped_column(Numeric(14, 2))
    salary_currency: Mapped[str | None] = mapped_column(String(3))
    salary_period: Mapped[SalaryPeriod] = mapped_column(_enum(SalaryPeriod, "salary_period"),
                                                        default=SalaryPeriod.unknown)
    salary_source: Mapped[SalarySource] = mapped_column(_enum(SalarySource, "salary_source"),
                                                        default=SalarySource.not_disclosed)
    visa_sponsorship: Mapped[bool | None] = mapped_column(Boolean)
    english_language: Mapped[bool | None] = mapped_column(Boolean)
    description: Mapped[str | None] = mapped_column(Text)
    responsibilities: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)
    qualifications: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)
    skills: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    education_requirement: Mapped[str | None] = mapped_column(Text)
    categories: Mapped[list[str]] = mapped_column(ARRAY(String(40)), default=list)  # carbon, cdr, esg ...
    industry: Mapped[str | None] = mapped_column(String(120))
    relevance_score: Mapped[float | None] = mapped_column(Float)  # sector relevance from specialist agent
    source_url: Mapped[str] = mapped_column(String(1500))
    apply_url: Mapped[str | None] = mapped_column(String(1500))
    normalized_url: Mapped[str] = mapped_column(String(1500), index=True)
    content_hash: Mapped[str] = mapped_column(String(64), index=True)
    posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deadline_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    discovered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # last time its source listed it
    verification_status: Mapped[VerificationStatus] = mapped_column(
        _enum(VerificationStatus, "verification_status"), default=VerificationStatus.open_unverified)
    extraction_confidence: Mapped[float] = mapped_column(Float, default=0.5)
    duplicate_of_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("jobs.id", ondelete="SET NULL"),
                                                              index=True)
    is_fixture: Mapped[bool] = mapped_column(Boolean, default=False)  # test fixtures, never in production
    # An admin said this is not a duplicate, so automatic dedupe leaves it alone
    dedupe_exempt: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    raw: Mapped[dict] = mapped_column(JSONB, default=dict)
    embedding: Mapped[list[float] | None] = mapped_column(Vector(EMBEDDING_DIM))

    source: Mapped[JobSource] = relationship()
    company: Mapped["Company | None"] = relationship(back_populates="jobs")  # noqa: F821


class JobHistory(Base):
    """Every change to a job's tracked fields, so status and description edits are auditable."""
    __tablename__ = "job_history"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    job_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), index=True)
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    change_type: Mapped[str] = mapped_column(String(40))  # content | status | deadline
    changes: Mapped[dict] = mapped_column(JSONB, default=dict)  # {field: [old, new]}


class JobVerification(Base):
    __tablename__ = "job_verifications"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    job_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), index=True)
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    method: Mapped[str] = mapped_column(String(40))  # source_api | http_check | page_content
    http_status: Mapped[int | None]
    final_url: Mapped[str | None] = mapped_column(String(1500))
    apply_link_ok: Mapped[bool | None] = mapped_column(Boolean)
    result_status: Mapped[VerificationStatus] = mapped_column(_enum(VerificationStatus, "verification_status"))
    evidence: Mapped[dict] = mapped_column(JSONB, default=dict)  # snippets, signals found
    suspicious_flags: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    error: Mapped[str | None] = mapped_column(Text)


class JobMatch(TimestampMixin, Base):
    __tablename__ = "job_matches"
    __table_args__ = (UniqueConstraint("job_id", "profile_id"), Index("ix_job_matches_score", "overall_score"))

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    job_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), index=True)
    profile_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("candidate_profiles.id", ondelete="CASCADE"),
                                                  index=True)
    overall_score: Mapped[float] = mapped_column(Float)
    component_scores: Mapped[dict] = mapped_column(JSONB, default=dict)
    weights_used: Mapped[dict] = mapped_column(JSONB, default=dict)
    matching_skills: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    missing_skills: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    experience_gaps: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)
    education_fit: Mapped[str | None] = mapped_column(Text)
    location_fit: Mapped[str | None] = mapped_column(Text)
    relevance_explanation: Mapped[str | None] = mapped_column(Text)
    recommendations: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)
    method: Mapped[str] = mapped_column(String(20), default="rules")  # rules | rules+embedding | claude


class JobReport(TimestampMixin, Base):
    """'Report incorrect listing' submissions."""
    __tablename__ = "job_reports"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    job_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    reason: Mapped[str] = mapped_column(String(60))  # expired | wrong_location | scam | duplicate | other
    details: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="open")
