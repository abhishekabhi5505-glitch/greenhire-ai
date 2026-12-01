import enum


class UserRole(str, enum.Enum):
    user = "user"
    admin = "admin"


class SourceStatus(str, enum.Enum):
    fully_integrated = "fully_integrated"
    partially_integrated = "partially_integrated"
    awaiting_credentials = "awaiting_credentials"
    unavailable = "unavailable"
    temporarily_failing = "temporarily_failing"


class SourceKind(str, enum.Enum):
    api = "api"
    rss = "rss"
    ats = "ats"  # Greenhouse / Lever / Ashby public job-board APIs
    search = "search"  # Tavily, SerpAPI (Google Jobs)
    career_page = "career_page"
    manual = "manual"


class WorkArrangement(str, enum.Enum):
    remote = "remote"
    hybrid = "hybrid"
    onsite = "onsite"
    field_based = "field_based"
    unknown = "unknown"


class RemoteScope(str, enum.Enum):
    worldwide = "worldwide"
    region_restricted = "region_restricted"
    country_restricted = "country_restricted"
    not_remote = "not_remote"
    unknown = "unknown"


class EmploymentType(str, enum.Enum):
    full_time = "full_time"
    part_time = "part_time"
    contract = "contract"
    freelance = "freelance"
    internship = "internship"
    consultancy = "consultancy"
    temporary = "temporary"
    unknown = "unknown"


class ExperienceLevel(str, enum.Enum):
    fresher = "fresher"
    y0_2 = "0-2"
    y2_5 = "2-5"
    y5_8 = "5-8"
    y8_plus = "8+"
    unknown = "unknown"


class SalaryPeriod(str, enum.Enum):
    annual = "annual"
    monthly = "monthly"
    daily = "daily"
    hourly = "hourly"
    unknown = "unknown"


class SalarySource(str, enum.Enum):
    disclosed = "disclosed"  # stated in the posting
    estimated = "estimated"  # never shown as confirmed
    not_disclosed = "not_disclosed"


class VerificationStatus(str, enum.Enum):
    verified_open = "verified_open"
    open_unverified = "open_unverified"
    closing_soon = "closing_soon"
    expired = "expired"
    removed = "removed"
    verification_required = "verification_required"


class ApplicationStage(str, enum.Enum):
    interested = "interested"
    saved = "saved"
    applied = "applied"
    recruiter_contacted = "recruiter_contacted"
    assessment = "assessment"
    interview_scheduled = "interview_scheduled"
    interview_completed = "interview_completed"
    offer_received = "offer_received"
    rejected = "rejected"
    withdrawn = "withdrawn"


class ContactVerification(str, enum.Enum):
    verified_public = "verified_public"  # seen on a public page we stored the URL of
    unverified = "unverified"


class ParseStatus(str, enum.Enum):
    pending = "pending"
    parsed = "parsed"
    failed = "failed"


class AgentRunStatus(str, enum.Enum):
    queued = "queued"
    running = "running"
    succeeded = "succeeded"
    partial = "partial"
    failed = "failed"


class ScheduleFrequency(str, enum.Enum):
    every_3h = "every_3h"
    every_6h = "every_6h"
    every_12h = "every_12h"
    daily = "daily"
    weekly = "weekly"


class NotificationChannel(str, enum.Enum):
    in_app = "in_app"
    email = "email"
