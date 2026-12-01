"""Himalayas public jobs API, search endpoint (20 results a page). An optional free key raises the rate limit."""
from app.core.config import get_settings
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

PERIODS = {"year": "annual", "yearly": "annual", "annual": "annual", "month": "monthly", "monthly": "monthly",
           "hour": "hourly", "hourly": "hourly", "day": "daily", "daily": "daily"}


class HimalayasConnector(Connector):
    URL = "https://himalayas.app/jobs/api/search"
    PAGES = 2

    def fetch(self, queries):
        key = get_settings().himalayas_api_key
        headers = {"Authorization": f"Bearer {key.get_secret_value()}"} if key else {}
        seen = set()
        for q in queries:
            for page in range(1, self.PAGES + 1):
                data = self.get_json(self.URL, params={"q": q, "page": page}, headers=headers)
                if isinstance(data, dict) and data.get("ok") is False:
                    raise ConnectorError(f"Himalayas: {data.get('errors') or 'request refused'}")
                jobs = data.get("jobs") or []
                for j in jobs:
                    jid = j.get("guid") or j.get("applicationLink")
                    if not jid or jid in seen:
                        continue
                    seen.add(jid)
                    places = [p if isinstance(p, str) else (p.get("name") or "") for p in j.get("locationRestrictions") or []]
                    lo, hi = num(j.get("minSalary")), num(j.get("maxSalary"))
                    yield RawJob(
                        external_id=str(jid), title=(j.get("title") or "").strip(),
                        company_name=(j.get("companyName") or "").strip() or "Not stated",
                        source_url=j.get("guid") or j.get("applicationLink"), apply_url=j.get("applicationLink"),
                        location_raw="Remote" + (f" ({', '.join(p for p in places if p)})" if any(places) else ""),
                        description=html_to_text(j.get("description")), posted_at=parse_dt(j.get("pubDate")),
                        deadline_at=parse_dt(j.get("expiryDate")), salary_min=lo, salary_max=hi,
                        salary_currency=j.get("currency") if (lo or hi) else None,
                        salary_period=PERIODS.get(str(j.get("salaryPeriod") or "").lower()) if (lo or hi) else None,
                        employment_type=employment(j.get("employmentType")), arrangement_hint=WorkArrangement.remote,
                        tags=list(j.get("categories") or []), company_logo_url=j.get("companyLogo") or None)
                if len(jobs) < 20:
                    break
