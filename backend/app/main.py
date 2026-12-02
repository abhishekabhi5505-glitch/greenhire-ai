from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import (
    agents,
    applications,
    auth,
    companies,
    health,
    jobs,
    me,
    notifications,
    profiles,
    sources,
    stats,
    toolkit,
)
from app.core.config import get_settings
from app.db.session import SessionLocal
from app.services.source_registry import sync_sources

settings = get_settings()


@asynccontextmanager
async def lifespan(_: FastAPI):
    with SessionLocal() as db:
        sync_sources(db)
        from app.services.companies import sync_seed
        sync_seed(db)  # the watch list from the brief; idempotent and never overwrites research
        db.commit()
    yield


app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan,
              docs_url="/api/docs", openapi_url="/api/openapi.json")


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if settings.is_production:
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return response


app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])
app.include_router(health.router, prefix=settings.api_prefix)
for r in (agents.router, applications.router, auth.router, companies.router, jobs.router, me.router,
          notifications.router, profiles.router, sources.router, stats.router, toolkit.router):
    app.include_router(r, prefix=settings.api_prefix)
