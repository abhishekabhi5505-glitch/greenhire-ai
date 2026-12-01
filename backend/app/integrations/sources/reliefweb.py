"""ReliefWeb jobs API v2 (needs an approved RELIEFWEB_APPNAME). Humanitarian and development jobs."""
from app.core.config import get_settings
from app.integrations.sources.base import Connector, NotConfigured, RawJob, html_to_text, parse_dt


class ReliefWebConnector(Connector):
    URL = "https://api.reliefweb.int/v2/jobs"

    def fetch(self, queries):
        app = get_settings().reliefweb_appname
        if not app:
            raise NotConfigured("Set RELIEFWEB_APPNAME")
        body = {
            "query": {"value": " OR ".join(f'"{q}"' for q in queries), "operator": "OR"},
            "fields": {"include": ["title", "body", "url", "url_alias", "date.created", "date.closing", "source.name",
                                   "country.name", "city.name", "type.name", "career_categories.name"]},
            "sort": ["date.created:desc"], "limit": 100,
        }
        data = self.post_json(self.URL, params={"appname": app}, json=body)
        for item in data.get("data", []):
            f = item.get("fields") or {}
            src = f.get("source") or []
            places = [c.get("name") for c in (f.get("city") or []) + (f.get("country") or []) if c.get("name")]
            yield RawJob(
                external_id=str(item.get("id")), title=(f.get("title") or "").strip(),
                company_name=(src[0].get("name") if src else None) or "Not stated",
                source_url=f.get("url_alias") or f.get("url") or f"https://reliefweb.int/job/{item.get('id')}",
                location_raw=", ".join(places) or None, description=html_to_text(f.get("body")),
                posted_at=parse_dt((f.get("date") or {}).get("created")),
                deadline_at=parse_dt((f.get("date") or {}).get("closing")),
                tags=[c.get("name") for c in f.get("career_categories") or [] if c.get("name")])
