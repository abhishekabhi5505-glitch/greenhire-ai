"""Fixed-window rate limiting backed by Redis. Fails open (logs) if Redis is down, so auth stays usable."""
import logging
import time

from fastapi import HTTPException, Request, status
from redis import Redis
from redis.exceptions import RedisError

from app.core.config import get_settings

log = logging.getLogger(__name__)
_redis: Redis | None = None


def _client() -> Redis:
    global _redis
    if _redis is None:
        _redis = Redis.from_url(get_settings().redis_url, socket_timeout=1, socket_connect_timeout=2)
    return _redis


def client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for")
    return fwd.split(",")[0].strip() if fwd else (request.client.host if request.client else "unknown")


def hit(bucket: str, limit: int, window_seconds: int = 60) -> None:
    key = f"rl:{bucket}:{int(time.time() // window_seconds)}"
    try:
        pipe = _client().pipeline()
        pipe.incr(key)
        pipe.expire(key, window_seconds)
        count = pipe.execute()[0]
    except RedisError as exc:
        log.warning("rate limiter unavailable: %s", exc)
        return
    if count > limit:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many requests. Try again in a minute.")


def limit_auth(request: Request) -> None:
    hit(f"auth:{client_ip(request)}", get_settings().auth_rate_limit_per_minute)
