"""Tavily web search (needs TAVILY_API_KEY), restricted to employer ATS job pages.

Search results are leads, not verified postings, so every job from here is marked for verification.
"""
import re
from typing import ClassVar

from app.core.config import get_settings
from app.integrations.sources.base import Connector, NotConfigured, RawJob

ATS_DOMAINS = ["boards.greenhouse.io", "job-boards.greenhouse.io", "jobs.lever.co", "jobs.ashbyhq.com",
               "apply.workable.com"]
JOBLIKE = re.compile(r"/(jobs?|careers?|vacanc(y|ies)|positions?|openings?|opportunit(y|ies))(/|$|\?)|gh_jid=", re.IGNORECASE)


class TavilyConnector(Connector):
    URL = "https://api.tavily.com/search"
    domains: ClassVar[list[str]] = ATS_DOMAINS

    def company_for(self, url: str) -> str:
        m = re.search(r"https?://[^/]+/([^/?#]+)", url)
        return m.group(1).replace("-", " ").title() + " (from URL)" if m else "Not stated"

    def search(self, query: str, domains: list[str]) -> list[dict]:
        key = get_settings().tavily_api_key
        if not key:
            raise NotConfigured("Set TAVILY_API_KEY")
        data = self.post_json(self.URL, headers={"Authorization": f"Bearer {key.get_secret_value()}"},
                              json={"query": query, "max_results": 10, "include_domains": domains,
                                    "search_depth": "basic"})
        return data.get("results", [])

    def fetch(self, queries):
        seen = set()
        for q in queries:
            for r in self.search(f"{q} job", self.domains):
                url = r.get("url")
                if not url or url in seen or not JOBLIKE.search(url):
                    continue
                seen.add(url)
                yield RawJob(external_id=url[:250], title=(r.get("title") or "").strip()[:400] or "Untitled posting",
                             company_name=self.company_for(url), source_url=url, description=r.get("content"),
                             needs_verification=True)
