"""The source registry: every job source GreenHire knows about and how it may be accessed.

Rules this file encodes:
* A source is only "fully_integrated" when a connector exists AND its credentials (if any) are present.
* Sites with no public API whose terms forbid automated access (LinkedIn, Naukri, Glassdoor, ...) are never
  scraped. They are marked "unavailable" and, where possible, reached indirectly through an authorised search
  provider (SerpAPI's Google Jobs engine), which is recorded in `fallback`.
"""
from dataclasses import dataclass, field

from app.models.enums import SourceKind


@dataclass(frozen=True)
class SourceSpec:
    key: str
    name: str
    kind: SourceKind
    region: str  # global | india | org | company
    homepage_url: str
    access_method: str
    credential_env_vars: tuple[str, ...] = ()
    connector: str | None = None  # dotted name of connector class once implemented
    blocked_reason: str | None = None  # why direct access is not allowed
    fallback: str | None = None  # how we still reach these listings legitimately
    site_filter: str | None = None  # domain used for search-provider site: queries
    rate_limit_per_minute: int = 30
    tags: tuple[str, ...] = field(default_factory=tuple)
    terms_notes: str | None = None  # what the provider's terms ask of us
    default_enabled: bool = True  # False when the terms need an owner decision before use
    min_interval_minutes: int = 60  # never run this source more often than this


NO_API = "No public jobs API for third parties; terms of service prohibit automated scraping."
VIA_GOOGLE = "Listings that the site syndicates to Google Jobs are reachable through SerpAPI (needs SERPAPI_API_KEY)."
VIA_SEARCH = "Discovered through an authorised web search provider (Tavily or SerpAPI) restricted to this domain."

SEARCH = ("TAVILY_API_KEY",)

SOURCES: list[SourceSpec] = [
    # ---- Aggregators with official, open APIs or feeds -------------------------------------------------
    SourceSpec("remoteok", "Remote OK", SourceKind.api, "global", "https://remoteok.com",
               "Official public JSON API (attribution link required)", rate_limit_per_minute=6,
               connector="app.integrations.sources.remoteok.RemoteOKConnector",
               terms_notes="Link back to the Remote OK job URL (followed, no nofollow) and name Remote OK as the "
                           "source. Do not use the Remote OK logo."),
    SourceSpec("weworkremotely", "We Work Remotely", SourceKind.rss, "global", "https://weworkremotely.com",
               "Official category RSS feeds", rate_limit_per_minute=10,
               connector="app.integrations.sources.weworkremotely.WWRConnector",
               terms_notes="Public RSS feeds. Link to the original posting and credit We Work Remotely."),
    SourceSpec("remotive", "Remotive", SourceKind.api, "global", "https://remotive.com",
               "Official public API (max ~4 requests/day recommended, attribution required)",
               rate_limit_per_minute=2, connector="app.integrations.sources.remotive.RemotiveConnector",
               min_interval_minutes=360, default_enabled=False,
               terms_notes="Max ~4 calls a day; link back and credit Remotive; jobs are delayed 24h. Their terms "
                           "forbid showing Remotive jobs to collect sign-ups, and GreenHire requires a login, so this "
                           "source is off until the owner decides it is fine for personal use."),
    SourceSpec("himalayas", "Himalayas", SourceKind.api, "global", "https://himalayas.app",
               "Official public jobs API (search endpoint)", rate_limit_per_minute=10,
               connector="app.integrations.sources.himalayas.HimalayasConnector",
               terms_notes="Public API. Link to the original posting and credit Himalayas."),
    SourceSpec("jobicy", "Jobicy", SourceKind.api, "global", "https://jobicy.com",
               "Official public remote-jobs API", rate_limit_per_minute=6,
               connector="app.integrations.sources.jobicy.JobicyConnector",
               terms_notes="Credit Jobicy with a direct link; apply buttons must go to the original job URL."),
    SourceSpec("arbeitnow", "Arbeitnow", SourceKind.api, "global", "https://www.arbeitnow.com",
               "Official public job-board API (Europe focus)", rate_limit_per_minute=10,
               connector="app.integrations.sources.arbeitnow.ArbeitnowConnector",
               terms_notes="Free public API, do not abuse, link back appreciated. Commercial use needs their OK."),
    SourceSpec("reliefweb", "ReliefWeb", SourceKind.api, "global", "https://reliefweb.int/jobs",
               "Official API v2; requires a pre-approved appname from ReliefWeb",
               credential_env_vars=("RELIEFWEB_APPNAME",),
               connector="app.integrations.sources.reliefweb.ReliefWebConnector"),
    SourceSpec("adzuna", "Adzuna (incl. Adzuna India)", SourceKind.api, "global", "https://developer.adzuna.com",
               "Official search API (free developer key)", credential_env_vars=("ADZUNA_APP_ID", "ADZUNA_APP_KEY"),
               connector="app.integrations.sources.adzuna.AdzunaConnector"),
    SourceSpec("ats_boards", "Employer ATS boards (Greenhouse, Lever, Ashby)", SourceKind.ats, "company",
               "https://boards.greenhouse.io", "Official public job-board APIs that employers publish",
               connector="app.integrations.sources.ats.ATSConnector"),
    # ---- Authorised search providers --------------------------------------------------------------------
    SourceSpec("google_jobs", "Google Jobs (via SerpAPI)", SourceKind.search, "global",
               "https://serpapi.com/google-jobs-api", "SerpAPI google_jobs engine",
               credential_env_vars=("SERPAPI_API_KEY",), rate_limit_per_minute=20,
               connector="app.integrations.sources.serpapi_jobs.GoogleJobsConnector"),
    SourceSpec("tavily", "Tavily web search", SourceKind.search, "global", "https://tavily.com",
               "Tavily search API, used for career pages and niche boards", credential_env_vars=SEARCH,
               connector="app.integrations.sources.tavily_search.TavilyConnector"),
    # ---- Major portals without a permitted API -------------------------------------------------------------
    SourceSpec("linkedin", "LinkedIn Jobs", SourceKind.manual, "global", "https://www.linkedin.com/jobs",
               "None permitted", blocked_reason=NO_API, fallback=VIA_GOOGLE),
    SourceSpec("indeed", "Indeed", SourceKind.manual, "global", "https://www.indeed.com",
               "None permitted (Publisher API closed to new partners)", blocked_reason=NO_API, fallback=VIA_GOOGLE),
    SourceSpec("glassdoor", "Glassdoor", SourceKind.manual, "global", "https://www.glassdoor.com",
               "None permitted", blocked_reason=NO_API, fallback=VIA_GOOGLE),
    SourceSpec("wellfound", "Wellfound", SourceKind.manual, "global", "https://wellfound.com",
               "None permitted", blocked_reason=NO_API, fallback=VIA_GOOGLE),
    SourceSpec("flexjobs", "FlexJobs", SourceKind.manual, "global", "https://www.flexjobs.com",
               "None permitted", blocked_reason="Listings are behind a paid login.", fallback=None),
    # ---- Climate / impact boards (reached through search providers) ----------------------------------------
    *[SourceSpec(k, n, SourceKind.search, "global", u, VIA_SEARCH, credential_env_vars=SEARCH, site_filter=d,
                 connector="app.integrations.sources.site_search.SiteSearchConnector", tags=("climate",))
      for k, n, u, d in [
          ("climatebase", "Climatebase", "https://climatebase.org/jobs", "climatebase.org"),
          ("terra_do", "Terra.do", "https://www.terra.do/climate-jobs", "terra.do"),
          ("climate_people", "Climate People", "https://climatepeople.com", "climatepeople.com"),
          ("work_on_climate", "Work on Climate", "https://workonclimate.org", "workonclimate.org"),
          ("green_jobs_network", "Green Jobs Network", "https://greenjobs.net", "greenjobs.net"),
          ("devex", "Devex", "https://www.devex.com/jobs", "devex.com"),
          ("impactpool", "Impactpool", "https://www.impactpool.org", "impactpool.org"),
          ("idealist", "Idealist", "https://www.idealist.org", "idealist.org"),
      ]],
    # ---- Multilaterals, NGOs, research institutes ----------------------------------------------------------
    *[SourceSpec(k, n, SourceKind.career_page, "org", u, VIA_SEARCH, credential_env_vars=SEARCH, site_filter=d,
                 connector="app.integrations.sources.site_search.SiteSearchConnector", tags=("org",))
      for k, n, u, d in [
          ("un_careers", "UN Careers", "https://careers.un.org", "careers.un.org"),
          ("undp", "UNDP Careers", "https://jobs.undp.org", "undp.org"),
          ("world_bank", "World Bank Careers", "https://www.worldbank.org/en/about/careers", "worldbank.org"),
          ("ifc", "IFC Careers", "https://www.ifc.org/en/about/careers", "ifc.org"),
          ("irena", "IRENA Careers", "https://www.irena.org/About/Employment", "irena.org"),
          ("iucn", "IUCN Careers", "https://iucn.org/about-iucn/work-iucn", "iucn.org"),
          ("wwf", "WWF Careers", "https://wwf.panda.org/act/work_with_us", "panda.org"),
          ("wri", "WRI Careers", "https://www.wri.org/careers", "wri.org"),
          ("tnc", "The Nature Conservancy", "https://www.nature.org/en-us/about-us/careers", "nature.org"),
          ("conservation_intl", "Conservation International", "https://www.conservation.org/careers",
           "conservation.org"),
          ("gggi", "GGGI Careers", "https://gggi.org/careers", "gggi.org"),
          ("giz", "GIZ Careers", "https://jobs.giz.de", "giz.de"),
          ("snv", "SNV Careers", "https://www.snv.org/careers", "snv.org"),
          ("fao", "FAO Careers", "https://www.fao.org/employment", "fao.org"),
          ("ifad", "IFAD Careers", "https://www.ifad.org/en/careers", "ifad.org"),
          ("adb", "ADB Careers", "https://www.adb.org/work-with-us/careers", "adb.org"),
          ("cgiar", "CGIAR Careers", "https://www.cgiar.org/careers", "cgiar.org"),
          ("teri", "TERI Careers", "https://www.teriin.org/careers", "teriin.org"),
          ("ceew", "CEEW Careers", "https://www.ceew.in/careers", "ceew.in"),
      ]],
    # ---- Indian portals ---------------------------------------------------------------------------------------
    *[SourceSpec(k, n, SourceKind.manual, "india", u, "None permitted", blocked_reason=NO_API, fallback=VIA_GOOGLE)
      for k, n, u in [
          ("naukri", "Naukri", "https://www.naukri.com"),
          ("foundit", "Foundit", "https://www.foundit.in"),
          ("timesjobs", "TimesJobs", "https://www.timesjobs.com"),
          ("shine", "Shine", "https://www.shine.com"),
          ("iimjobs", "iimjobs", "https://www.iimjobs.com"),
          ("cutshort", "Cutshort", "https://cutshort.io"),
          ("apna", "Apna", "https://apna.co"),
      ]],
    SourceSpec("devnetjobs_india", "DevNetJobs India", SourceKind.search, "india", "https://www.devnetjobsindia.org",
               VIA_SEARCH, credential_env_vars=SEARCH, site_filter="devnetjobsindia.org",
               connector="app.integrations.sources.site_search.SiteSearchConnector"),
]

SOURCES_BY_KEY = {s.key: s for s in SOURCES}
