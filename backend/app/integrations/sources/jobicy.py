"""Jobicy public API. Terms: credit Jobicy with a direct link, apply buttons go to the original job URL."""
import html

from app.integrations.sources.base import Connector, RawJob, employment, html_to_text, num, parse_dt
from app.models.enums import WorkArrangement

PERIODS = {"yearly": "annual", "annual": "annual", "monthly": "monthly", "hourly": "hourly", "daily": "daily"}


class JobicyConnector(Connector):
    URL = "https://jobicy.com/api/v2/remote-jobs"

    def fetch(self, queries):
        data = self.get_json(self.URL, params={"count": 100})  # tag filtering is unreliable; filter afterwards
        for j in data.get("jobs", []):
            if not j.get("id") or not j.get("url"):
                continue
            lo, hi = num(j.get("salaryMin")), num(j.get("salaryMax"))
            geo = j.get("jobGeo")
            yield RawJob(
                external_id=str(j["id"]), title=html.unescape(j.get("jobTitle") or "").strip(),
                company_name=html.unescape(j.get("companyName") or "").strip() or "Not stated", source_url=j["url"],
                location_raw=f"Remote ({geo})" if geo and geo.lower() != "anywhere" else "Remote, anywhere" if geo else "Remote",
                description=html_to_text(j.get("jobDescription")), posted_at=parse_dt(j.get("pubDate")),
                deadline_at=parse_dt(j.get("expiryDate")), salary_min=lo, salary_max=hi,
                salary_currency=j.get("salaryCurrency") if (lo or hi) else None,
                salary_period=PERIODS.get(str(j.get("salaryPeriod") or "").lower()) if (lo or hi) else None,
                employment_type=employment(j.get("jobType")), arrangement_hint=WorkArrangement.remote,
                tags=list(j.get("jobIndustry") or []), company_logo_url=j.get("companyLogo") or None)
