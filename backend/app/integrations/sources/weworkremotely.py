"""We Work Remotely public RSS feed."""
import feedparser

from app.integrations.sources.base import Connector, RawJob, employment, html_to_text, parse_dt
from app.models.enums import WorkArrangement


class WWRConnector(Connector):
    URL = "https://weworkremotely.com/remote-jobs.rss"

    def fetch(self, queries):
        feed = feedparser.parse(self.get_text(self.URL))
        for e in feed.entries:
            title = e.get("title", "")
            company, sep, role = title.partition(": ")
            if not sep:
                company, role = "Not stated", title
            link = e.get("link")
            if not link or not role:
                continue
            region = (e.get("region") or "").strip()
            yield RawJob(
                external_id=e.get("id") or link, title=role.strip(), company_name=company.strip() or "Not stated",
                source_url=link, location_raw=f"Remote ({region})" if region else "Remote",
                description=html_to_text(e.get("summary") or e.get("description")),
                posted_at=parse_dt(e.get("published")), employment_type=employment(e.get("type")),
                arrangement_hint=WorkArrangement.remote,
                tags=[c for c in (e.get("category") or "").split(",") if c.strip()])
