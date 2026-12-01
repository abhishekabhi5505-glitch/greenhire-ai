"""Climate boards and organisation career sites reached through Tavily search on their own domain.

The employer is the organisation for career sites (e.g. UNDP). For job boards (e.g. Climatebase) the employer
is not known from a search result, so it is recorded as "Not stated".
"""
from app.integrations.sources.base import RawJob
from app.integrations.sources.tavily_search import JOBLIKE, TavilyConnector
from app.models.enums import SourceKind


class SiteSearchConnector(TavilyConnector):
    def fetch(self, queries):
        site = self.config.get("site_filter") or self.spec.site_filter
        org = self.spec.name.removesuffix(" Careers") if self.spec.kind == SourceKind.career_page else None
        seen = set()
        for q in queries:
            for r in self.search(f"{q} job vacancy", [site]):
                url = r.get("url")
                if not url or url in seen or not JOBLIKE.search(url):
                    continue
                seen.add(url)
                yield RawJob(external_id=url[:250], title=(r.get("title") or "").strip()[:400] or "Untitled posting",
                             company_name=org or "Not stated", source_url=url, description=r.get("content"),
                             needs_verification=True, tags=[f"via {self.spec.name}"])
