"""Employer job boards on Greenhouse, Lever and Ashby, read through their official public posting APIs."""
from app.integrations.ats_boards import BOARDS
from app.integrations.sources.base import (
    Connector,
    ConnectorError,
    RawJob,
    employment,
    html_to_text,
    num,
    parse_dt,
)
from app.models.enums import WorkArrangement

WORKPLACE = {"remote": WorkArrangement.remote, "hybrid": WorkArrangement.hybrid, "on-site": WorkArrangement.onsite,
             "onsite": WorkArrangement.onsite, "inperson": WorkArrangement.onsite, "in_person": WorkArrangement.onsite}
INTERVAL = {"per-year-salary": "annual", "per-month-salary": "monthly", "per-hour-wage": "hourly",
            "per-day-wage": "daily", "1 YEAR": "annual", "YEAR": "annual", "MONTH": "monthly", "HOUR": "hourly"}


class ATSConnector(Connector):
    def boards(self) -> list[dict]:
        seen = set()
        out = []
        for b in BOARDS + [b for b in self.config.get("boards", []) if isinstance(b, dict)]:
            if (b["ats"], b["slug"].lower()) not in seen:
                seen.add((b["ats"], b["slug"].lower()))
                out.append(b)
        return out

    def fetch(self, queries):
        failed = 0
        self.complete_companies: list[str] = []  # boards read in full, so a missing job really left the board
        for b in self.boards():
            try:
                yield from getattr(self, f"_{b['ats']}")(b)
                self.complete_companies.append(b["company"])
            except ConnectorError as exc:
                failed += 1
                self.warnings.append(f"{b['company']} ({b['ats']}): {exc}")
        if failed and failed == len(self.boards()):
            raise ConnectorError("Every employer board failed")

    def _base(self, b, **kw) -> RawJob:
        return RawJob(company_name=b["company"], sector_hint=b.get("sector"), company_is_climate=b.get("climate", True),
                      **kw)

    def _greenhouse(self, b):
        data = self.get_json(f"https://boards-api.greenhouse.io/v1/boards/{b['slug']}/jobs", params={"content": "true"})
        for j in data.get("jobs", []):
            loc = (j.get("location") or {}).get("name")
            yield self._base(b, external_id=f"gh:{b['slug']}:{j['id']}", title=j.get("title", "").strip(),
                             source_url=j.get("absolute_url"), location_raw=loc, description=html_to_text(j.get("content")),
                             posted_at=parse_dt(j.get("first_published") or j.get("updated_at")))

    def _lever(self, b):
        data = self.get_json(f"https://api.lever.co/v0/postings/{b['slug']}", params={"mode": "json"})
        for j in data if isinstance(data, list) else []:
            cats = j.get("categories") or {}
            parts = [j.get("descriptionPlain") or ""]
            for lst in j.get("lists") or []:
                parts.append(f"\n{lst.get('text', '')}\n{html_to_text(lst.get('content')) or ''}")
            parts.append(j.get("additionalPlain") or "")
            sal = j.get("salaryRange") or {}
            lo, hi = num(sal.get("min")), num(sal.get("max"))
            yield self._base(b, external_id=f"lv:{b['slug']}:{j['id']}", title=(j.get("text") or "").strip(),
                             source_url=j.get("hostedUrl"), apply_url=j.get("applyUrl"),
                             location_raw=cats.get("location"), description="\n".join(p for p in parts if p).strip() or None,
                             posted_at=parse_dt(j.get("createdAt")), employment_type=employment(cats.get("commitment")),
                             arrangement_hint=WORKPLACE.get(str(j.get("workplaceType") or "").lower(), WorkArrangement.unknown),
                             salary_min=lo, salary_max=hi, salary_currency=sal.get("currency") if (lo or hi) else None,
                             salary_period=INTERVAL.get(sal.get("interval") or "") if (lo or hi) else None)

    def _ashby(self, b):
        data = self.get_json(f"https://api.ashbyhq.com/posting-api/job-board/{b['slug']}",
                             params={"includeCompensation": "true"})
        for j in data.get("jobs", []):
            if j.get("isListed") is False:
                continue
            locs = [j.get("location")] + [s.get("location") for s in j.get("secondaryLocations") or [] if isinstance(s, dict)]
            arr = WORKPLACE.get(str(j.get("workplaceType") or "").lower().replace("-", ""), WorkArrangement.unknown)
            if arr == WorkArrangement.unknown and j.get("isRemote"):
                arr = WorkArrangement.remote
            yield self._base(b, external_id=f"ab:{b['slug']}:{j.get('id') or j.get('jobUrl')}",
                             title=(j.get("title") or "").strip(), source_url=j.get("jobUrl"), apply_url=j.get("applyUrl"),
                             location_raw=", ".join(x for x in locs if x) or None,
                             description=j.get("descriptionPlain") or html_to_text(j.get("descriptionHtml")),
                             posted_at=parse_dt(j.get("publishedAt")), employment_type=employment(j.get("employmentType")),
                             arrangement_hint=arr)
