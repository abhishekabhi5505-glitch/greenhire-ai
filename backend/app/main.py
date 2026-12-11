from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from app.api.routes import (
    admin,
    agents,
    applications,
    auth,
    companies,
    health,
    internal,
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
from app.services.admin import record_exception
from app.services.source_registry import sync_sources

settings = get_settings()


@asynccontextmanager
async def lifespan(_: FastAPI):
    if settings.migrate_on_startup:  # serverless: there is no start script to run them
        from app.db.migrate import upgrade_head
        await run_in_threadpool(upgrade_head)
    with SessionLocal() as db:
        sync_sources(db)
        from app.services.companies import sync_seed
        sync_seed(db)  # the watch list from the brief; idempotent and never overwrites research
        db.commit()
    yield


_docs = not settings.is_production or settings.api_docs_in_production
app = FastAPI(title=settings.app_name, version="1.0.0", lifespan=lifespan, redoc_url=None,
              docs_url="/api/docs" if _docs else None, openapi_url="/api/openapi.json" if _docs else None)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if settings.is_production:
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return response


@app.exception_handler(Exception)
async def unhandled_error(request: Request, exc: Exception):
    """Unhandled errors are stored for the admin error log. The client gets no internal details."""
    await run_in_threadpool(record_exception, request.method, request.url.path, exc)
    return JSONResponse({"detail": "Something went wrong on our side. It has been logged."}, status_code=500)


app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])
app.include_router(health.router, prefix=settings.api_prefix)
for r in (admin.router, agents.router, applications.router, auth.router, companies.router, internal.router, jobs.router,
          me.router, notifications.router, profiles.router, sources.router, stats.router, toolkit.router):
    app.include_router(r, prefix=settings.api_prefix)
