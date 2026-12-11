"""Application settings. Every secret comes from the environment; nothing is hardcoded."""
import json
import os
from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "GreenHire AI"
    environment: Literal["development", "test", "production"] = "development"
    debug: bool = False
    api_prefix: str = "/api/v1"
    # The interactive API docs are on in development and off in production unless this is true
    api_docs_in_production: bool = False
    cors_origins: Annotated[list[str], NoDecode] = Field(default_factory=lambda: ["http://localhost:3000"])

    # Database / cache
    database_url: str = "postgresql+psycopg://greenhire:greenhire@localhost:5432/greenhire"
    redis_url: str = "redis://localhost:6379/0"
    # Public address of the web app, used for links in emails
    frontend_url: str = "http://localhost:3000"

    # Auth (built-in JWT auth; Supabase is optional and replaces it when configured)
    jwt_secret: SecretStr = SecretStr("dev-only-insecure-secret-change-me-in-env")
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 60 * 24
    auth_cookie_name: str = "gh_session"
    # Emails that are given the admin role when they register: a JSON list or plain comma separated emails
    admin_emails: Annotated[list[str], NoDecode] = Field(default_factory=list)
    auth_rate_limit_per_minute: int = 10
    supabase_url: str | None = None
    supabase_anon_key: SecretStr | None = None
    supabase_jwt_secret: SecretStr | None = None

    # AI
    anthropic_api_key: SecretStr | None = None
    anthropic_model: str = "claude-opus-5-5"
    anthropic_fast_model: str = "claude-haiku-5-5"
    embedding_provider: Literal["local", "voyage"] = "local"
    voyage_api_key: SecretStr | None = None

    # Search providers
    tavily_api_key: SecretStr | None = None
    serpapi_api_key: SecretStr | None = None
    himalayas_api_key: SecretStr | None = None  # optional: raises Himalayas' anonymous rate limit
    reliefweb_appname: str | None = None  # ReliefWeb requires a pre-approved appname
    adzuna_app_id: str | None = None
    adzuna_app_key: SecretStr | None = None

    # Email notifications
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: SecretStr | None = None
    smtp_from: str | None = None
    resend_api_key: SecretStr | None = None

    # Serverless hosting (Vercel). Off by default, so Docker and Render behave as before.
    # serverless=true: long jobs get a time budget, run migrations on a cold start, keep CV files in the database
    serverless: bool = False
    # Seconds a background job may run before it stops and leaves the rest for the next run. Empty means no limit,
    # except on serverless where it defaults to 240 (Vercel Hobby stops a function at 300 seconds)
    task_time_budget_seconds: int | None = None
    run_migrations_on_startup: bool | None = None  # defaults to the value of serverless
    cv_storage: Literal["disk", "database", "auto"] = "auto"  # auto: database on serverless, disk otherwise
    # Background jobs through Upstash QStash: it calls the API back, so each job gets its own function run
    qstash_url: str = "https://qstash.upstash.io"
    qstash_token: SecretStr | None = None
    qstash_current_signing_key: SecretStr | None = None
    qstash_next_signing_key: SecretStr | None = None
    # Public https address of the API itself, used by QStash to call back. On Vercel it falls back to the
    # project's production address
    api_public_url: str | None = None
    # A scheduler other than QStash (cron-job.org, GitHub Actions) can call /internal/cron with this bearer secret
    cron_secret: SecretStr | None = None

    # Files
    upload_dir: str = "./storage/uploads"
    max_upload_mb: int = 10
    # Fernet key used to encrypt integration secrets stored in the DB
    secrets_encryption_key: SecretStr | None = None

    # Crawling etiquette
    http_user_agent: str = "GreenHireBot/0.1 (+https://github.com/greenhire; respectful job discovery)"
    http_timeout_seconds: float = 20.0
    default_source_rate_limit_per_minute: int = 30

    @field_validator("cors_origins", "admin_emails", mode="before")
    @classmethod
    def _split_list(cls, v):
        # Accept '["a", "b"]' as well as 'a, b' so a hosting dashboard can take a plain list
        if isinstance(v, str):
            v = v.strip()
            if v.startswith("["):
                return json.loads(v)
            return [x.strip() for x in v.split(",") if x.strip()]
        return v

    @field_validator("database_url", mode="before")
    @classmethod
    def _sqlalchemy_url(cls, v):
        # Hosts such as Render and Railway hand out postgres:// URLs; SQLAlchemy needs the psycopg driver named
        if isinstance(v, str):
            for prefix in ("postgres://", "postgresql://"):
                if v.startswith(prefix):
                    return "postgresql+psycopg://" + v[len(prefix):]
        return v

    def model_post_init(self, context, /) -> None:
        if self.serverless and self.max_upload_mb > 4:
            self.max_upload_mb = 4  # Vercel refuses request bodies over 4.5 MB
        if self.environment == "production" and self.jwt_secret.get_secret_value() in ("", "dev-only-insecure-secret-change-me-in-env",
                                                                                        "change-me"):
            raise ValueError("JWT_SECRET must be set to a strong random value in production")

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @property
    def time_budget(self) -> int | None:
        if self.task_time_budget_seconds:
            return self.task_time_budget_seconds
        return 240 if self.serverless else None

    @property
    def migrate_on_startup(self) -> bool:
        return self.serverless if self.run_migrations_on_startup is None else self.run_migrations_on_startup

    @property
    def cv_in_database(self) -> bool:
        return self.cv_storage == "database" or (self.cv_storage == "auto" and self.serverless)

    @property
    def qstash_enabled(self) -> bool:
        return bool(self.qstash_token and self.qstash_token.get_secret_value() and self.public_api_base)

    @property
    def public_api_base(self) -> str | None:
        if self.api_public_url:
            return self.api_public_url.rstrip("/")
        host = os.environ.get("VERCEL_PROJECT_PRODUCTION_URL")
        return f"https://{host}" if host else None


@lru_cache
def get_settings() -> Settings:
    return Settings()
