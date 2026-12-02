"""Import every model so Alembic autogenerate and Base.metadata see them."""
from app.db.base import Base  # noqa: F401
from app.models.company import Company, Contact, Recruiter  # noqa: F401
from app.models.job import Job, JobHistory, JobMatch, JobReport, JobSource, JobVerification  # noqa: F401
from app.models.profile import CandidateProfile, CVDocument, ProfileSkill, Skill  # noqa: F401
from app.models.tracking import (  # noqa: F401
                                 AgentRun,
                                 ApiIntegration,
                                 Application,
                                 ApplicationDocument,
                                 ApplicationEvent,
                                 ErrorLog,
                                 Notification,
                                 SavedJob,
                                 SavedSearch,
                                 ScheduledTask,
                                 SearchHistory,
)
from app.models.user import AuditLog, User, UserPreference  # noqa: F401
