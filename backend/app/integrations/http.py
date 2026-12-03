"""Polite HTTP for connectors: identifying User-Agent, timeouts, per-source pacing, robots.txt for pages."""
import logging
import time
import urllib.robotparser
from urllib.parse import urlsplit

import httpx
from redis import Redis
from redis.exceptions import RedisError

from app.core.config import get_settings

log = logging.getLogger(__name__)
_redis: Redis | None = None


def _r() -> Redis:
    global _redis
    if _redis is None:
        _redis = Redis.from_url(get_settings().redis_url, socket_timeout=1, socket_connect_timeout=2)
    return _redis


def pace(source_key: str, per_minute: int) -> None:
    """Wait so that requests to one source are at least 60/per_minute seconds apart (shared across workers)."""
    gap = 60.0 / max(per_minute, 1)
    key = f"pace:{source_key}"
    try:
        now = time.time()
        last = float(_r().get(key) or 0)
        wait = last + gap - now
        if wait > 0:
            time.sleep(min(wait, 60))
        _r().set(key, time.time(), ex=3600)
    except RedisError as exc:  # no Redis: fall back to a fixed local gap
        log.warning("pacing without redis: %s", exc)
        time.sleep(min(gap, 10))


def client() -> httpx.Client:
    s = get_settings()
    return httpx.Client(headers={"User-Agent": s.http_user_agent, "Accept": "application/json, */*;q=0.5"},
                        timeout=httpx.Timeout(30.0, connect=10.0), follow_redirects=True)


_robots: dict[str, urllib.robotparser.RobotFileParser] = {}


def robots_allowed(http: httpx.Client, url: str) -> bool:
    """For fetching HTML pages (not APIs). Unknown or unreachable robots.txt counts as not allowed."""
    parts = urlsplit(url)
    base = f"{parts.scheme}://{parts.netloc}"
    rp = _robots.get(base)
    if rp is None:
        rp = urllib.robotparser.RobotFileParser()
        try:
            res = http.get(f"{base}/robots.txt")
            rp.parse(res.text.splitlines() if res.status_code == 200 else ([] if res.status_code == 404 else
                                                                          ["User-agent: *", "Disallow: /"]))
        except httpx.HTTPError:
            rp.parse(["User-agent: *", "Disallow: /"])
        _robots[base] = rp
    return rp.can_fetch(get_settings().http_user_agent, url)
