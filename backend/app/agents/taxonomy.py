"""Climate, carbon and sustainability vocabulary shared by the CV parser, the Specialist agent and matching.

Each skill has a canonical name, a category and the aliases that count as evidence for it. Matching is done on
word boundaries, case-insensitively, so "MRV" does not match inside "dMRV" unless dMRV lists it.
"""
import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Term:
    name: str
    category: str  # standard | domain | method | tool | technical | soft
    aliases: tuple[str, ...] = ()
    sectors: tuple[str, ...] = ()  # job categories this term signals


T = Term
TERMS: list[Term] = [
    # ---- Standards, registries, frameworks -----------------------------------------------------------
    T("Verra VCS", "standard", ("verra", "vcs", "verified carbon standard"), ("carbon",)),
    T("VM0042", "standard", ("vm0042", "vm00042", "vm 0042", "improved agricultural land management methodology"),
      ("carbon", "agriculture")),
    T("Gold Standard", "standard", ("gold standard",), ("carbon",)),
    T("CDM", "standard", ("cdm", "clean development mechanism"), ("carbon",)),
    T("Article 6", "standard", ("article 6", "article 6.2", "article 6.4", "itmo", "itmos"), ("carbon", "climate_policy")),
    T("CCTS", "standard", ("ccts", "carbon credit trading scheme"), ("carbon", "climate_policy")),
    T("NDC", "standard", ("ndc", "ndcs", "nationally determined contribution"), ("climate_policy",)),
    T("GHG Protocol", "standard", ("ghg protocol", "greenhouse gas protocol"), ("carbon_accounting",)),
    T("ISO 14064", "standard", ("iso 14064", "iso14064"), ("carbon_accounting",)),
    T("ISO 14067", "standard", ("iso 14067", "iso14067"), ("carbon_accounting", "lca")),
    T("ISO 14001", "standard", ("iso 14001", "iso14001"), ("sustainability",)),
    T("IPCC Guidelines", "standard", ("ipcc",), ("carbon_accounting",)),
    T("Plan Vivo", "standard", ("plan vivo",), ("carbon", "nbs")),
    T("Puro.earth", "standard", ("puro.earth", "puro earth", "puro standard"), ("cdr",)),
    T("Isometric", "standard", ("isometric",), ("cdr",)),
    T("SBTi", "standard", ("sbti", "science based targets", "science-based targets"), ("sustainability",)),
    T("CSRD", "standard", ("csrd", "corporate sustainability reporting directive", "esrs"), ("esg",)),
    T("BRSR", "standard", ("brsr", "business responsibility and sustainability report"), ("esg",)),
    T("GRI", "standard", ("gri", "global reporting initiative"), ("esg",)),
    T("TCFD", "standard", ("tcfd", "issb", "ifrs s1", "ifrs s2"), ("esg", "climate_risk")),
    T("CDP", "standard", ("cdp disclosure", "cdp reporting", "cdp questionnaire"), ("esg",)),
    T("CBAM", "standard", ("cbam", "carbon border adjustment"), ("climate_policy", "carbon_accounting")),
    T("EU Taxonomy", "standard", ("eu taxonomy",), ("esg", "climate_finance")),
    # ---- Domain concepts ---------------------------------------------------------------------------
    T("Carbon Markets", "domain", ("carbon market", "carbon markets", "voluntary carbon market", "vcm",
                                   "compliance carbon market"), ("carbon",)),
    T("Carbon Credits", "domain", ("carbon credit", "carbon credits", "carbon offset", "carbon offsets"), ("carbon",)),
    T("Carbon Project Development", "domain", ("carbon project development", "project design document", "pdd",
                                               "carbon project"), ("carbon",)),
    T("MRV", "method", ("mrv", "monitoring, reporting and verification", "monitoring reporting and verification",
                        "monitoring, reporting, and verification"), ("mrv", "carbon")),
    T("dMRV", "method", ("dmrv", "digital mrv", "digital monitoring"), ("mrv", "climate_tech")),
    T("GHG Accounting", "method", ("ghg accounting", "greenhouse gas accounting", "carbon accounting", "ghg inventory",
                                   "carbon footprint", "emissions inventory"), ("carbon_accounting",)),
    T("Scope 1, 2 and 3", "method", ("scope 1", "scope 2", "scope 3", "scope emissions"), ("carbon_accounting",)),
    T("Life Cycle Assessment", "method", ("lca", "life cycle assessment", "life-cycle assessment"), ("lca",)),
    T("Carbon Dioxide Removal", "domain", ("cdr", "carbon dioxide removal", "carbon removal", "carbon removals"),
      ("cdr",)),
    T("Biochar", "domain", ("biochar", "bio-char", "pyrolysis"), ("biochar", "cdr")),
    T("BECCS", "domain", ("beccs",), ("cdr",)),
    T("DACCS", "domain", ("daccs", "direct air capture", "dac"), ("cdr",)),
    T("Enhanced Rock Weathering", "domain", ("enhanced rock weathering", "erw", "enhanced weathering"), ("cdr",)),
    T("Carbon Sequestration", "domain", ("carbon sequestration", "sequestration"), ("cdr", "nbs")),
    T("Soil Organic Carbon", "domain", ("soil organic carbon", "soc", "soil carbon"), ("agriculture", "carbon")),
    T("Agricultural Land Management", "domain", ("alm", "improved agricultural land management", "ialm",
                                                 "agricultural land management"), ("agriculture", "carbon")),
    T("Regenerative Agriculture", "domain", ("regenerative agriculture", "regen ag", "regenerative farming",
                                            "conservation agriculture"), ("agriculture",)),
    T("Direct Seeded Rice", "domain", ("direct seeded rice", "dsr", "direct-seeded rice"), ("agriculture",)),
    T("Reduced Tillage", "domain", ("reduced tillage", "zero tillage", "no-till", "no till", "minimum tillage"),
      ("agriculture",)),
    T("Climate-Smart Agriculture", "domain", ("climate-smart agriculture", "climate smart agriculture", "csa"),
      ("agriculture",)),
    T("ARR", "domain", ("arr", "afforestation, reforestation", "afforestation", "reforestation"), ("nbs", "carbon")),
    T("REDD+", "domain", ("redd+", "redd"), ("nbs", "carbon")),
    T("Nature-Based Solutions", "domain", ("nature-based solutions", "nature based solutions", "nbs"), ("nbs",)),
    T("Biodiversity", "domain", ("biodiversity", "conservation"), ("biodiversity",)),
    T("ESG", "domain", ("esg", "environmental, social and governance", "environmental social governance"), ("esg",)),
    T("ESG Reporting", "domain", ("esg reporting", "sustainability reporting", "non-financial reporting"), ("esg",)),
    T("Sustainability Assurance", "domain", ("sustainability assurance", "limited assurance", "reasonable assurance"),
      ("esg",)),
    T("Corporate Sustainability", "domain", ("corporate sustainability", "csr", "net zero", "net-zero",
                                             "decarbonisation", "decarbonization"), ("sustainability",)),
    T("Climate Finance", "domain", ("climate finance", "green finance", "green bonds", "blended finance",
                                    "carbon finance"), ("climate_finance",)),
    T("Climate Risk", "domain", ("climate risk", "physical risk", "transition risk", "climate adaptation",
                                 "climate resilience"), ("climate_risk",)),
    T("Climate Policy", "domain", ("climate policy", "unfccc", "paris agreement"), ("climate_policy",)),
    T("Renewable Energy", "domain", ("renewable energy", "solar", "wind energy", "renewables"), ("renewable_energy",)),
    T("Green Hydrogen", "domain", ("green hydrogen", "electrolyser", "electrolyzer"), ("hydrogen",)),
    T("Circular Economy", "domain", ("circular economy", "circularity", "waste management", "recycling"),
      ("circular_economy",)),
    T("Sustainable Supply Chains", "domain", ("sustainable supply chain", "supply chain sustainability",
                                              "responsible sourcing"), ("supply_chain",)),
    T("Environmental Impact Assessment", "method", ("environmental impact assessment", "eia", "esia"),
      ("consulting",)),
    T("Remote Sensing", "technical", ("remote sensing", "satellite imagery", "earth observation", "sentinel-2",
                                      "landsat"), ("mrv", "climate_tech")),
    # ---- Field / programme skills ------------------------------------------------------------------
    T("Farmer Onboarding", "domain", ("farmer onboarding", "farmer enrolment", "farmer enrollment",
                                      "farmer registration"), ("agriculture",)),
    T("Field Data Collection", "method", ("field data collection", "data collection", "field survey", "field surveys",
                                          "household survey"), ()),
    T("Capacity Building", "soft", ("capacity building", "farmer training", "training of farmers", "trainings"), ()),
    T("Project Monitoring", "method", ("project monitoring", "monitoring and evaluation", "m&e", "meal"), ()),
    T("Project Management", "soft", ("project management", "programme management", "program management"), ()),
    T("Stakeholder Engagement", "soft", ("stakeholder engagement", "community engagement", "community mobilisation",
                                         "community mobilization"), ()),
    T("Team Coordination", "soft", ("team coordination", "team management", "team leadership", "coordinated a team"), ()),
    T("Report Writing", "soft", ("report writing", "technical writing", "documentation"), ()),
    # ---- Tools -------------------------------------------------------------------------------------
    T("Excel", "tool", ("excel", "ms excel", "microsoft excel", "spreadsheets"), ()),
    T("Power BI", "tool", ("power bi", "powerbi"), ()),
    T("Tableau", "tool", ("tableau",), ()),
    T("Python", "tool", ("python",), ()),
    T("R", "tool", ("r programming", "rstudio", "r studio"), ()),
    T("SQL", "tool", ("sql", "postgresql", "mysql"), ()),
    T("GIS", "tool", ("gis", "qgis", "arcgis"), ("mrv",)),
    T("Google Earth Engine", "tool", ("google earth engine", "gee"), ("mrv",)),
    T("KoboToolbox", "tool", ("kobotoolbox", "kobo toolbox", "kobo collect", "kobocollect", "odk", "open data kit"), ()),
    T("SimaPro", "tool", ("simapro", "gabi", "openlca", "ecoinvent"), ("lca",)),
    T("Microsoft Office", "tool", ("ms office", "microsoft office", "word", "powerpoint"), ()),
]

_PATTERNS: list[tuple[Term, re.Pattern]] = []
for term in TERMS:
    alts = sorted({term.name.lower(), *term.aliases}, key=len, reverse=True)
    body = "|".join(re.escape(a) for a in alts)
    # Short all-caps acronyms (<= 4 chars) must match case-sensitively to avoid "soc" in "social", "arr" in "array"
    _PATTERNS.append((term, re.compile(rf"(?<![\w-])(?:{body})(?![\w-])", re.IGNORECASE)))

_ACRONYM_CASE_SENSITIVE = {"soc", "dsr", "arr", "alm", "nbs", "cdr", "dac", "erw", "csa", "pdd", "lca", "eia", "gee",
                           "r", "csr", "meal", "word", "gri", "cdp", "ndc", "vcs", "cdm", "itmo", "odk"}


def find_terms(text: str) -> dict[str, dict]:
    """Return {canonical name: {category, sectors, evidence}} for every term found in text."""
    found: dict[str, dict] = {}
    for term, pattern in _PATTERNS:
        for m in pattern.finditer(text):
            hit = m.group(0)
            if hit.lower() in _ACRONYM_CASE_SENSITIVE and not hit.isupper():
                continue
            start, end = max(0, m.start() - 80), min(len(text), m.end() + 80)
            evidence = " ".join(text[start:end].split())
            found[term.name] = {"category": term.category, "sectors": list(term.sectors), "evidence": evidence}
            break
    return found


def normalize_skill(name: str) -> str:
    return re.sub(r"[^a-z0-9+#]+", " ", name.lower()).strip()


TERMS_BY_NAME = {t.name: t for t in TERMS}
