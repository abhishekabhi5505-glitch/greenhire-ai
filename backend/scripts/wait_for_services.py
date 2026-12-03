"""Wait for the database and Redis before the app starts, and say what is happening.

Used by start.sh so a host's log shows where startup is (and why it is stuck) instead of staying silent.
Never prints passwords. Exits 1 if the database is still unreachable after about five minutes.
"""
import sys
import time
from urllib.parse import urlsplit

import psycopg
from redis import Redis

from app.core.config import get_settings


def where(url: str) -> str:
    u = urlsplit(url.replace("postgresql+psycopg://", "postgresql://"))
    return f"{u.hostname}:{u.port or ''}{u.path}"


def main() -> int:
    s = get_settings()
    db_url = s.database_url.replace("postgresql+psycopg://", "postgresql://")
    print(f"[greenhire] database: {where(s.database_url)}  redis: {where(s.redis_url)}", flush=True)
    for attempt in range(1, 31):
        try:
            with psycopg.connect(db_url, connect_timeout=10) as conn:
                version = conn.execute("SHOW server_version").fetchone()[0]
            print(f"[greenhire] database reachable (Postgres {version})", flush=True)
            break
        except Exception as exc:  # noqa: BLE001
            print(f"[greenhire] database not reachable yet (attempt {attempt}/30): "
                  f"{type(exc).__name__}: {str(exc).strip()[:200]}", flush=True)
            time.sleep(10)
    else:
        print("[greenhire] giving up: the database never answered. Check DATABASE_URL and that the database is "
              "available and in the same region.", flush=True)
        return 1
    try:
        Redis.from_url(s.redis_url, socket_timeout=3, socket_connect_timeout=5).ping()
        print("[greenhire] redis reachable", flush=True)
    except Exception as exc:  # noqa: BLE001
        # The app still runs without Redis (rate limits fall back), so only warn
        print(f"[greenhire] warning: redis not reachable: {type(exc).__name__}: {str(exc).strip()[:200]}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
