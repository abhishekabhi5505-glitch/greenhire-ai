"""Connector contract. A connector turns one provider's response into RawJob records and nothing else:
no database access, no guessing. Missing values stay None and are shown as "Not disclosed" / "Not stated".
"""
import html
import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from html.parser import HTMLParser
from typing import ClassVar

import httpx

from app.integrations.catalog import SourceSpec
from app.integrations.http import pace
from app.models.enums import EmploymentType, WorkArrangement

# Default discovery queries. Connectors with a search parameter use these; feed-only sources are filtered
# afterwards by the Specialist agent.
CLIMATE_QUERIES = ["carbon", "climate", "sustainability", "ESG", "MRV", "carbon removal", "renewable energy",
                   "net zero", "GHG", "biochar", "regenerative agriculture"]


class ConnectorError(Exception):
    pass


class NotConfigured(ConnectorError):
    pass


@dataclass
class RawJob:
    external_id: str
    title: str
    company_name: str
    source_url: str
    apply_url: str | None = None
    location_raw: str | None = None
    description: str | None = None  # plain text
    posted_at: datetime | None = None
    deadline_at: datetime | None = None
    salary_min: float | None = None
    salary_max: float | None = None
    salary_currency: str | None = None
    salary_period: str | None = None  # annual | monthly | daily | hourly
    employment_type: EmploymentType = EmploymentType.unknown
    arrangement_hint: WorkArrangement = WorkArrangement.unknown
    tags: list[str] = field(default_factory=list)
    company_logo_url: str | None = None
    sector_hint: str | None = None  # e.g. employer known to be in carbon markets
    company_is_climate: bool = False  # employer is on GreenHire's climate watch list
    needs_verification: bool = False  # search-provider leads that may not be a single live posting


class Connector:
    """Subclasses implement fetch(). Use self.get_json / self.get_text so pacing and errors are uniform."""

    def __init__(self, spec: SourceSpec, http: httpx.Client, config: dict | None = None):
        self.spec, self.http, self.config = spec, http, config or {}
        self.requests = 0
        self.warnings: list[str] = []

    def fetch(self, queries: list[str]) -> Iterator[RawJob]:  # pragma: no cover - interface
        raise NotImplementedError

    def _request(self, method: str, url: str, **kw) -> httpx.Response:
        pace(self.spec.key, self.spec.rate_limit_per_minute)
        self.requests += 1
        try:
            res = self.http.request(method, url, **kw)
        except httpx.HTTPError as exc:
            raise ConnectorError(f"{self.spec.name}: network error {type(exc).__name__}") from exc
        if res.status_code == 429:
            raise ConnectorError(f"{self.spec.name}: rate limited (429)")
        if res.status_code in (401, 403):
            raise ConnectorError(f"{self.spec.name}: access refused ({res.status_code}). Check credentials or terms.")
        if res.status_code >= 400:
            raise ConnectorError(f"{self.spec.name}: HTTP {res.status_code}")
        return res

    def get_json(self, url: str, **kw):
        res = self._request("GET", url, **kw)
        try:
            return res.json()
        except ValueError as exc:
            raise ConnectorError(f"{self.spec.name}: response was not JSON") from exc

    def post_json(self, url: str, **kw):
        res = self._request("POST", url, **kw)
        try:
            return res.json()
        except ValueError as exc:
            raise ConnectorError(f"{self.spec.name}: response was not JSON") from exc

    def get_text(self, url: str, **kw) -> str:
        return self._request("GET", url, **kw).text


# ---------------------------------------------------------------- helpers shared by connectors

class _Text(HTMLParser):
    BLOCK: ClassVar[set[str]] = {"p", "div", "br", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "section", "article"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.skip += 1
        elif tag == "li":
            self.out.append("\n- ")
        elif tag in self.BLOCK:
            self.out.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.skip = max(0, self.skip - 1)
        elif tag in self.BLOCK:
            self.out.append("\n")

    def handle_data(self, data):
        if not self.skip:
            self.out.append(data)


def html_to_text(raw: str | None, limit: int = 20000) -> str | None:
    """HTML (possibly entity-escaped) to plain text with line breaks and '- ' bullets. Never returns markup."""
    if not raw:
        return None
    s = raw if "<" in raw else html.unescape(raw)
    p = _Text()
    p.feed(s)
    text = "".join(p.out)
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(r"^-\s*\n+(?=\S)", "- ", text, flags=re.MULTILINE)  # <li><p>…</p></li> keeps the text on the bullet
    text = re.sub(r"^(- [^\n]*)\n{2,}(?=- )", r"\1\n", text, flags=re.MULTILINE)  # and consecutive bullets stay one list
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return text[:limit] or None


def parse_dt(v) -> datetime | None:
    if v in (None, "", 0):
        return None
    try:
        if isinstance(v, (int, float)) or (isinstance(v, str) and v.isdigit()):
            n = float(v)
            return datetime.fromtimestamp(n / 1000 if n > 1e11 else n, UTC)
        d = datetime.fromisoformat(str(v))
        return d if d.tzinfo else d.replace(tzinfo=UTC)
    except (ValueError, OSError, OverflowError):
        from email.utils import parsedate_to_datetime
        try:
            d = parsedate_to_datetime(str(v))
            return d if d.tzinfo else d.replace(tzinfo=UTC)
        except (TypeError, ValueError):
            return None


def num(v) -> float | None:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if f > 0 else None


EMPLOYMENT = {
    "full_time": EmploymentType.full_time, "full-time": EmploymentType.full_time, "fulltime": EmploymentType.full_time,
    "full time": EmploymentType.full_time, "permanent": EmploymentType.full_time,
    "parttime": EmploymentType.part_time,
    "part_time": EmploymentType.part_time, "part-time": EmploymentType.part_time, "part time": EmploymentType.part_time,
    "contract": EmploymentType.contract, "contractor": EmploymentType.contract, "temporary": EmploymentType.temporary,
    "freelance": EmploymentType.freelance, "internship": EmploymentType.internship, "intern": EmploymentType.internship,
    "consultancy": EmploymentType.consultancy, "consultant": EmploymentType.consultancy,
}


def employment(v) -> EmploymentType:
    if isinstance(v, list):
        v = v[0] if v else None
    return EMPLOYMENT.get(str(v or "").strip().lower(), EmploymentType.unknown)
