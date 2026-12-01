"""Google Jobs through SerpAPI (needs SERPAPI_API_KEY).

This is how LinkedIn, Naukri, Indeed and other portals that forbid scraping are reached: we read Google's
public job index through an authorised API and link to the apply page Google lists. We never fetch those sites.
"""
import re
from datetime import UTC, datetime, timedelta

from app.core.config import get_settings
from app.integrations.sources.base import Connector, NotConfigured, RawJob, employment
from app.models.enums import WorkArrangement

REL = re.compile(r"(\d+)\+?\s*(hour|day|week|month)s?\s+ago", re.IGNORECASE)


def relative(v: str | None) -> datetime | None:
    m = REL.search(v or "")
    if not m:
        return None
    n, unit = int(m.group(1)), m.group(2).lower()
    days = {"hour": n / 24, "day": n, "week": 7 * n, "month": 30 * n}[unit]
    return datetime.now(UTC) - timedelta(days=days)


class GoogleJobsConnector(Connector):
    URL = "https://serpapi.com/search.json"

    def fetch(self, queries):
        key = get_settings().serpapi_api_key
        if not key:
            raise NotConfigured("Set SERPAPI_API_KEY")
        locations = self.config.get("locations", ["India", None])  # None = no location filter
        for q in queries:
            for loc in locations:
                params = {"engine": "google_jobs", "q": q, "hl": "en", "api_key": key.get_secret_value()}
                if loc:
                    params["location"] = loc
                data = self.get_json(self.URL, params=params)
                for j in data.get("jobs_results", []):
                    opts = [o for o in j.get("apply_options") or [] if o.get("link")]
                    link = opts[0]["link"] if opts else j.get("share_link")
                    if not link or not j.get("job_id"):
                        continue
                    ext = j.get("detected_extensions") or {}
                    yield RawJob(
                        external_id=j["job_id"][:250], title=(j.get("title") or "").strip(),
                        company_name=(j.get("company_name") or "").strip() or "Not stated", source_url=link,
                        location_raw=j.get("location"), description=j.get("description"),
                        posted_at=relative(ext.get("posted_at")), employment_type=employment(ext.get("schedule_type")),
                        arrangement_hint=WorkArrangement.remote if ext.get("work_from_home") else WorkArrangement.unknown,
                        tags=[f"via {j['via']}"] if j.get("via") else [])
