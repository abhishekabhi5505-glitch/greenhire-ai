"""Specialist agent: decides which climate sectors a job belongs to and how relevant it is to GreenHire.

Deterministic. Uses the shared taxonomy plus sector keywords, gives title matches more weight than body
matches, and records which phrases triggered each category so the tag can be explained.
"""
import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.runtime import agent_run
from app.agents.taxonomy import find_terms
from app.models import Job

# Sector keywords beyond the skill taxonomy. Matched on word boundaries, case-insensitive.
SECTOR_KEYWORDS: dict[str, tuple[str, ...]] = {
    "carbon": ("carbon market", "carbon markets", "carbon credit", "carbon credits", "carbon offset", "carbon project",
               "carbon projects", "voluntary carbon", "article 6", "carbon trading", "carbon program", "carbon programme"),
    "cdr": ("carbon removal", "carbon dioxide removal", "direct air capture", "enhanced weathering", "ocean alkalinity",
            "carbon capture", "ccs", "ccus"),
    "mrv": ("mrv", "dmrv", "measurement, reporting and verification", "monitoring, reporting and verification"),
    "esg": ("esg", "environmental, social and governance", "responsible investment", "sustainable finance", "brsr",
            "csrd", "sfdr", "tcfd", "issb"),
    "sustainability": ("sustainability", "sustainable", "net zero", "net-zero", "decarbonisation", "decarbonization"),
    "climate_finance": ("climate finance", "green bond", "green bonds", "blended finance", "climate fund", "impact investing"),
    "carbon_accounting": ("ghg accounting", "carbon accounting", "ghg inventory", "scope 3", "scope 1", "carbon footprint",
                          "emissions accounting"),
    "agriculture": ("regenerative agriculture", "soil carbon", "agroforestry", "climate-smart agriculture", "agritech"),
    "biochar": ("biochar",),
    "nbs": ("nature-based solutions", "reforestation", "afforestation", "redd+", "blue carbon", "mangrove", "forestry"),
    "renewable_energy": ("renewable energy", "renewables", "solar", "wind energy", "offshore wind", "energy storage",
                         "battery storage", "clean energy"),
    "climate_tech": ("climate tech", "climatetech", "cleantech", "clean tech"),
    "circular_economy": ("circular economy", "recycling", "waste management", "circularity"),
    "biodiversity": ("biodiversity", "conservation", "ecosystem restoration", "tnfd"),
    "climate_policy": ("climate policy", "climate change policy", "unfccc", "ndc", "ndcs", "climate diplomacy"),
    "climate_risk": ("climate risk", "climate resilience", "climate adaptation", "physical risk", "transition risk"),
    "hydrogen": ("green hydrogen", "hydrogen", "electrolyser", "electrolyzer"),
    "supply_chain": ("sustainable sourcing", "supply chain sustainability", "responsible sourcing", "eudr"),
    "lca": ("life cycle assessment", "life-cycle assessment", "lca", "environmental product declaration"),
    "consulting": ("environmental consultant", "environmental consulting", "sustainability consultant",
                   "sustainability consulting"),
    "development": ("international development", "livelihoods", "ngo", "development sector"),
}
_CASE_SENSITIVE = {"esg", "mrv", "ccs", "ccus", "lca", "ndc", "ndcs", "ngo", "brsr", "csrd", "sfdr", "tcfd",
                   "issb", "tnfd", "eudr"}
# Words that appear in ordinary company boilerplate ("we care about sustainability"). They can support a tag but
# never qualify a job on their own.
WEAK = {"sustainability", "sustainable", "recycling", "conservation", "solar", "clean energy", "renewables",
        "hydrogen", "forestry", "ngo", "livelihoods", "net zero", "net-zero", "carbon footprint", "waste management",
        "development sector", "esg", "corporate sustainability", "battery storage", "energy storage"}
_PATTERNS = {cat: [(kw, re.compile(rf"(?<![\w-]){re.escape(kw)}(?![\w-])", re.IGNORECASE)) for kw in kws]
             for cat, kws in SECTOR_KEYWORDS.items()}


def _hits(text: str) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for cat, pats in _PATTERNS.items():
        for kw, pat in pats:
            for m in pat.finditer(text):
                if kw in _CASE_SENSITIVE and not m.group(0).isupper():
                    continue
                out.setdefault(cat, []).append(m.group(0))
                break
    return out


def classify(title: str, description: str | None = None) -> dict:
    """Return categories, a 0..1 relevance score, taxonomy skills found, and the phrases behind each category."""
    title, body = title or "", description or ""
    title_hits, body_hits = _hits(title), _hits(body)
    terms = find_terms(f"{title}\n{body}")
    for name, t in terms.items():
        for sector in t["sectors"]:
            body_hits.setdefault(sector, []).append(name)

    score: dict[str, float] = {}
    for cat, words in title_hits.items():
        score[cat] = score.get(cat, 0) + 3 * len(words)
    for cat, words in body_hits.items():
        score[cat] = score.get(cat, 0) + len(set(words))
    # A category needs a title hit or at least two distinct body signals; one passing mention is not enough.
    categories = sorted((c for c, s in score.items() if c in title_hits or s >= 2), key=lambda c: -score[c])

    found = {w.lower() for words in body_hits.values() for w in words if w.lower() not in WEAK}
    # "scope 1" and "scope 1, 2 and 3" are one signal, not two
    strong = {w for w in found if not any(w != o and w in o for o in found)}
    if not categories:
        relevance = 0.0
    else:
        relevance = (0.6 if title_hits else 0.3) + 0.05 * len(strong)
        relevance = round(min(relevance, 1.0), 2)
    evidence = {c: sorted(set(title_hits.get(c, []) + body_hits.get(c, [])))[:6] for c in categories}
    # Is this a climate job (not just a job at a company that mentions climate)? Title says so, or the text
    # carries at least four distinct specific climate terms.
    is_climate = bool(title_hits) or len(strong) >= 4
    return {"categories": categories, "relevance_score": relevance, "skills": sorted(terms), "evidence": evidence,
            "is_climate_role": is_climate, "strong_signals": sorted(strong)[:12]}


def apply_to_job(job: Job) -> dict:
    result = classify(job.title, job.description)
    job.categories = sorted(set(job.categories or []) | set(result["categories"]))
    job.relevance_score = result["relevance_score"]
    job.skills = sorted(set(job.skills or []) | set(result["skills"]))
    return result


def run(db: Session, trigger: str = "manual", user_id=None, job_ids: list | None = None) -> dict:
    with agent_run(db, "specialist", trigger, user_id, {"job_ids": [str(j) for j in job_ids or []] or "all"}) as r:
        q = select(Job)
        if job_ids:
            q = q.where(Job.id.in_(job_ids))
        tagged = untagged = 0
        for job in db.scalars(q).yield_per(200):
            if apply_to_job(job)["categories"]:
                tagged += 1
            else:
                untagged += 1
            r.items_processed += 1
        r.output_summary = {"tagged": tagged, "not_climate_related": untagged}
        summary = dict(r.output_summary, run_id=str(r.id))
    return summary
