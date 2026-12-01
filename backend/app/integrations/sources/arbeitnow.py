"""Arbeitnow public job-board API (Europe focus, 300 jobs a page)."""
from app.integrations.sources.base import Connector, RawJob, employment, html_to_text, parse_dt
from app.models.enums import WorkArrangement


class ArbeitnowConnector(Connector):
    URL = "https://www.arbeitnow.com/api/job-board-api"
    PAGES = 3

    def fetch(self, queries):
        for page in range(1, self.PAGES + 1):
            data = self.get_json(self.URL, params={"page": page})
            for j in data.get("data", []):
                if not j.get("slug") or not j.get("url"):
                    continue
                yield RawJob(
                    external_id=j["slug"], title=(j.get("title") or "").strip(),
                    company_name=(j.get("company_name") or "").strip() or "Not stated", source_url=j["url"],
                    location_raw=j.get("location") or None, description=html_to_text(j.get("description")),
                    posted_at=parse_dt(j.get("created_at")), employment_type=employment(j.get("job_types")),
                    arrangement_hint=WorkArrangement.remote if j.get("remote") else WorkArrangement.unknown,
                    tags=list(j.get("tags") or []))
            if not (data.get("links") or {}).get("next"):
                break
