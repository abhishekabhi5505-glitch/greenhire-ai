"""Remote OK official JSON API. Terms: link back to the Remote OK URL (followed) and name Remote OK as source."""
import html

from app.integrations.sources.base import Connector, RawJob, html_to_text, num, parse_dt
from app.models.enums import WorkArrangement


class RemoteOKConnector(Connector):
    URL = "https://remoteok.com/api"

    def fetch(self, queries):
        data = self.get_json(self.URL)
        for j in data[1:] if isinstance(data, list) else []:
            if not isinstance(j, dict) or not j.get("id") or not j.get("position"):
                continue
            lo, hi = num(j.get("salary_min")), num(j.get("salary_max"))
            yield RawJob(
                external_id=str(j["id"]), title=html.unescape(j["position"]).strip(),
                company_name=html.unescape(j.get("company") or "").strip() or "Not stated",
                source_url=j.get("url") or f"https://remoteok.com/remote-jobs/{j['id']}",
                apply_url=j.get("apply_url") or None, location_raw=j.get("location") or "Remote",
                description=html_to_text(j.get("description")), posted_at=parse_dt(j.get("epoch") or j.get("date")),
                salary_min=lo, salary_max=hi, salary_currency="USD" if (lo or hi) else None,
                salary_period="annual" if (lo or hi) else None, arrangement_hint=WorkArrangement.remote,
                tags=[t for t in j.get("tags") or [] if isinstance(t, str)], company_logo_url=j.get("company_logo") or None)
