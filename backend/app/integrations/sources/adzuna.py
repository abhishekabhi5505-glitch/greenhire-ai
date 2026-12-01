"""Adzuna official search API (needs ADZUNA_APP_ID + ADZUNA_APP_KEY). Searches India and the UK by default.

Adzuna marks salaries it predicted itself (salary_is_predicted = "1"). Those are not stored, because GreenHire
only shows salaries that the posting states.
"""
from app.core.config import get_settings
from app.integrations.sources.base import Connector, NotConfigured, RawJob, html_to_text, num, parse_dt
from app.models.enums import EmploymentType

CONTRACT = {"permanent": EmploymentType.full_time, "contract": EmploymentType.contract}
TIME = {"full_time": EmploymentType.full_time, "part_time": EmploymentType.part_time}
CURRENCY = {"in": "INR", "gb": "GBP", "us": "USD", "de": "EUR", "nl": "EUR", "fr": "EUR", "au": "AUD", "ca": "CAD",
            "sg": "SGD", "za": "ZAR"}


class AdzunaConnector(Connector):
    def fetch(self, queries):
        s = get_settings()
        if not (s.adzuna_app_id and s.adzuna_app_key):
            raise NotConfigured("Set ADZUNA_APP_ID and ADZUNA_APP_KEY")
        for country in self.config.get("countries", ["in", "gb"]):
            for q in queries:
                data = self.get_json(f"https://api.adzuna.com/v1/api/jobs/{country}/search/1", params={
                    "app_id": s.adzuna_app_id, "app_key": s.adzuna_app_key.get_secret_value(), "what": q,
                    "results_per_page": 50, "content-type": "application/json", "max_days_old": 30})
                for j in data.get("results", []):
                    predicted = str(j.get("salary_is_predicted", "0")) == "1"
                    lo = None if predicted else num(j.get("salary_min"))
                    hi = None if predicted else num(j.get("salary_max"))
                    loc = (j.get("location") or {}).get("display_name")
                    yield RawJob(
                        external_id=f"{country}:{j['id']}", title=html_to_text(j.get("title")) or "",
                        company_name=(j.get("company") or {}).get("display_name") or "Not stated",
                        source_url=j.get("redirect_url"), location_raw=loc,
                        description=html_to_text(j.get("description")), posted_at=parse_dt(j.get("created")),
                        salary_min=lo, salary_max=hi, salary_currency=CURRENCY.get(country) if (lo or hi) else None,
                        salary_period="annual" if (lo or hi) else None,
                        employment_type=TIME.get(j.get("contract_time")) or CONTRACT.get(j.get("contract_type"))
                        or EmploymentType.unknown)
