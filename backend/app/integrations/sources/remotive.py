"""Remotive public API. Off by default: see the terms note in the catalog. At most ~4 calls a day."""
from app.integrations.sources.base import Connector, RawJob, employment, html_to_text, parse_dt
from app.models.enums import WorkArrangement


class RemotiveConnector(Connector):
    URL = "https://remotive.com/api/remote-jobs"

    def fetch(self, queries):
        data = self.get_json(self.URL)  # one call for the whole feed, filtered afterwards
        for j in data.get("jobs", []):
            if not j.get("id") or not j.get("url"):
                continue
            loc = j.get("candidate_required_location")
            yield RawJob(
                external_id=str(j["id"]), title=j.get("title", "").strip(),
                company_name=(j.get("company_name") or "").strip() or "Not stated", source_url=j["url"],
                location_raw=f"Remote ({loc})" if loc else "Remote", description=html_to_text(j.get("description")),
                posted_at=parse_dt(j.get("publication_date")), employment_type=employment(j.get("job_type")),
                arrangement_hint=WorkArrangement.remote, tags=list(j.get("tags") or []),
                company_logo_url=j.get("company_logo") or None)
