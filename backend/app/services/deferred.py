"""Start a background job, and check that a call to /internal really came from our scheduler.

With QStash configured (serverless) a job is published to QStash, which calls POST /api/v1/internal/jobs right away
in a fresh function run. Otherwise it runs in FastAPI's BackgroundTasks after the response, as it always has.
"""
import base64
import hashlib
import hmac
import logging
from urllib.parse import urlsplit

import httpx
import jwt
from fastapi import BackgroundTasks, HTTPException, Request, status

from app.core.config import get_settings
from app.workers import jobs

log = logging.getLogger(__name__)
JOBS_PATH = "/internal/jobs"


class DeferError(RuntimeError):
    pass


def publish(kind: str, args: dict) -> str:
    """Send one job to QStash. Returns its message id. No retries: a job that fails is logged as a failed agent
    run, and the oldest-first loops pick up the rest next time."""
    s = get_settings()
    dest = f"{s.public_api_base}{s.api_prefix}{JOBS_PATH}"
    try:
        res = httpx.post(f"{s.qstash_url.rstrip('/')}/v2/publish/{dest}", json={"kind": kind, "args": args},
                         headers={"Authorization": f"Bearer {s.qstash_token.get_secret_value()}",
                                  "Upstash-Retries": "0", "Upstash-Timeout": "300s"}, timeout=10)
        res.raise_for_status()
        return res.json().get("messageId", "")
    except (httpx.HTTPError, ValueError) as exc:
        log.warning("QStash publish failed: %s", exc)
        raise DeferError("The background job could not be started. Try again in a minute.") from exc


def defer(background: BackgroundTasks | None, kind: str, **args) -> dict:
    """Run jobs.JOBS[kind](**args) in the background. Arguments must be JSON-safe (use str for UUIDs)."""
    if kind not in jobs.JOBS:
        raise KeyError(kind)
    if get_settings().qstash_enabled:
        try:
            return {"queued": True, "message_id": publish(kind, args)}
        except DeferError as exc:
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from exc
    if background is None:
        return {"queued": True, "result": jobs.run(kind, args)}
    background.add_task(jobs.run, kind, args)
    return {"queued": True}


# ---------------------------------------------------------------- who may call /internal

def _qstash_ok(token: str, body: bytes, path: str) -> bool:
    s = get_settings()
    keys = [k.get_secret_value() for k in (s.qstash_current_signing_key, s.qstash_next_signing_key)
            if k and k.get_secret_value()]
    want = base64.urlsafe_b64encode(hashlib.sha256(body).digest()).decode().rstrip("=")
    for key in keys:
        try:
            claims = jwt.decode(token, key, algorithms=["HS256"], issuer="Upstash", leeway=30,
                                options={"require": ["iss", "sub", "exp", "nbf", "body"]})
        except jwt.PyJWTError:
            continue
        if not hmac.compare_digest(str(claims["body"]).rstrip("="), want):
            return False
        # The signed destination must be this endpoint (the host can differ behind Vercel's proxy)
        return urlsplit(str(claims["sub"])).path.rstrip("/") == path.rstrip("/")
    return False


async def require_scheduler(request: Request) -> None:
    """Allow a request signed by QStash, or one carrying `Authorization: Bearer <CRON_SECRET>`."""
    s = get_settings()
    body = await request.body()
    sig = request.headers.get("upstash-signature")
    if sig and _qstash_ok(sig, body, request.url.path):
        return
    secret = s.cron_secret.get_secret_value() if s.cron_secret else ""
    auth = request.headers.get("authorization", "")
    if secret and len(secret) >= 16 and hmac.compare_digest(auth.encode(), f"Bearer {secret}".encode()):
        return
    raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not allowed")
