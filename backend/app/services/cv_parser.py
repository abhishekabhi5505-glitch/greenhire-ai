"""Turn CV text into structured candidate data.

Two parsers share one output shape:
* rules  - runs on the server, no data leaves it. Always available.
* claude - Anthropic structured extraction. Only used when the user consented and a key is configured.
Neither parser may add facts that are not in the text: every skill carries the sentence it came from.
"""
import re
from datetime import date

from app.agents.taxonomy import find_terms

SECTION_ALIASES = {
    "summary": ("summary", "profile", "professional summary", "about me", "objective", "career objective"),
    "experience": ("experience", "work experience", "professional experience", "employment history",
                   "employment", "work history", "career history", "relevant experience"),
    "education": ("education", "academic background", "academics", "educational qualification",
                  "educational qualifications", "qualifications", "academic qualifications"),
    "skills": ("skills", "key skills", "technical skills", "core competencies", "competencies", "areas of expertise",
               "expertise", "skills and tools"),
    "certifications": ("certifications", "certificates", "courses", "training", "trainings", "licenses",
                       "certifications and training"),
    "projects": ("projects", "key projects", "project experience"),
    "achievements": ("achievements", "awards", "accomplishments", "honours", "honors"),
    "tools": ("tools", "software", "tools and software", "it skills", "computer skills"),
    "languages": ("languages", "language skills"),
    "interests": ("interests", "areas of interest", "technical interests"),
}
_HEADING = {alias: key for key, aliases in SECTION_ALIASES.items() for alias in aliases}

MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov",
                                      "dec"], start=1)}
_MON = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?"
_POINT = rf"(?:{_MON}\s*,?\s*\d{{4}}|\d{{1,2}}[/.-]\d{{4}}|\d{{4}})"
DATE_RANGE = re.compile(rf"(?P<start>{_POINT})\s*(?:-|–|—|to|till|until)\s*(?P<end>{_POINT}|present|current|now|date|ongoing)",
                        re.IGNORECASE)
BULLET = re.compile(r"^\s*(?:[-•*▪●◦·‣–]|\d+[.)])\s+")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
DEGREE = re.compile(r"\b(ph\.?\s?d|doctorate|m\.?\s?b\.?\s?a|pgdm|pgdba|m\.?\s?sc|msc|m\.?\s?tech|m\.?\s?a\b|master'?s?|"
                    r"b\.?\s?sc|bsc|b\.?\s?tech|b\.?\s?e\b|b\.?\s?a\b|b\.?\s?com|bachelor'?s?|diploma|graduate|"
                    r"post[- ]graduate|higher secondary|12th|10th)", re.IGNORECASE)
IN_PROGRESS = re.compile(r"\b(pursuing|ongoing|in progress|expected|currently enrolled|current)\b", re.IGNORECASE)


def _parse_point(s: str, is_end: bool = False) -> date | None:
    s = s.strip().lower().rstrip(".")
    if s in ("present", "current", "now", "date", "ongoing"):
        return date.today()
    m = re.match(rf"({_MON})\s*,?\s*(\d{{4}})", s)
    if m:
        return date(int(m.group(2)), MONTHS[m.group(1)[:3]], 1)
    m = re.match(r"(\d{1,2})[/.-](\d{4})", s)
    if m and 1 <= int(m.group(1)) <= 12:
        return date(int(m.group(2)), int(m.group(1)), 1)
    m = re.match(r"(\d{4})", s)
    if m:
        return date(int(m.group(1)), 12 if is_end else 1, 1)
    return None


def split_sections(text: str) -> dict[str, list[str]]:
    sections: dict[str, list[str]] = {"header": []}
    current = "header"
    for raw in text.split("\n"):
        line = raw.strip()
        if not line:
            continue
        key = re.sub(r"[^a-z& ]", "", line.lower()).strip()
        if len(line) <= 40 and key in _HEADING:
            current = _HEADING[key]
            sections.setdefault(current, [])
            continue
        sections.setdefault(current, []).append(line)
    return sections


def _guess_name(header: list[str]) -> str | None:
    for line in header[:4]:
        if EMAIL.search(line) or any(ch.isdigit() for ch in line):
            continue
        words = line.replace("|", " ").split()
        if 2 <= len(words) <= 4 and all(w[:1].isupper() and w.replace(".", "").replace("-", "").isalpha() for w in words):
            return " ".join(words)
    return None


def _split_title_org(line: str) -> tuple[str, str | None]:
    for sep in (" at ", " @ ", " | ", " – ", " - ", ", "):
        if sep in line:
            a, b = line.split(sep, 1)
            return a.strip(" ,|-–"), b.strip(" ,|-–") or None
    return line.strip(), None


def parse_experience(lines: list[str]) -> list[dict]:
    jobs: list[dict] = []
    pending: list[str] = []
    for line in lines:
        m = DATE_RANGE.search(line)
        if m:
            label = (line[: m.start()] + line[m.end():]).strip(" ,|()-–")
            header_lines = [*pending[-2:], label] if label else pending[-2:]
            header_lines = [h for h in header_lines if h]
            title, org = _split_title_org(header_lines[0]) if header_lines else ("", None)
            if len(header_lines) > 1 and not org:
                org = header_lines[1]
            start, end = _parse_point(m.group("start")), _parse_point(m.group("end"), is_end=True)
            current = m.group("end").lower() in ("present", "current", "now", "date", "ongoing")
            jobs.append({"title": title or None, "organization": org, "start": start.isoformat() if start else None,
                         "end": None if current else (end.isoformat() if end else None), "current": current,
                         "highlights": [], "raw_dates": m.group(0)})
            pending = []
        elif BULLET.match(line) and jobs:
            jobs[-1]["highlights"].append(BULLET.sub("", line).strip())
        elif jobs and not pending and len(line) > 60:
            jobs[-1]["highlights"].append(line)  # wrapped description line
        else:
            pending.append(line)
    if not jobs and lines:
        # No dates found: keep the lines as one unstructured entry rather than guessing
        jobs.append({"title": None, "organization": None, "start": None, "end": None, "current": False,
                     "highlights": [BULLET.sub("", ln) for ln in lines[:15]], "raw_dates": None})
    for job in jobs:
        if job["organization"] and "project" in job["organization"].lower():
            job["project"] = job["organization"]
    return jobs


def total_years(experience: list[dict]) -> float | None:
    spans = sorted((date.fromisoformat(j["start"]), date.fromisoformat(j["end"]) if j["end"] else date.today())
                   for j in experience if j.get("start"))
    if not spans:
        return None
    merged: list[list[date]] = []
    for s, e in spans:
        if merged and s <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], e)
        else:
            merged.append([s, e])
    days = sum((e - s).days for s, e in merged)
    return round(max(days, 0) / 365.25, 1)


def parse_education(lines: list[str]) -> list[dict]:
    out = []
    for line in lines:
        clean = BULLET.sub("", line)
        if not DEGREE.search(clean):
            if out and len(clean) < 120 and not out[-1].get("institution"):
                out[-1]["institution"] = clean
            continue
        years = re.findall(r"\b(19|20)\d{2}\b", clean)
        inst = None
        for sep in (" from ", " at ", ", ", " | ", " – ", " - "):
            if sep in clean:
                inst = clean.split(sep, 1)[1].strip()
                break
        if inst:
            inst = IN_PROGRESS.sub("", inst).replace("()", "").strip(" ,()-")
            inst = re.sub(r",?\s*\b(?:19|20)\d{2}\b.*$", "", inst).strip(" ,") or None
        out.append({"degree": clean.split(",")[0].split(" from ")[0].strip(), "institution": inst,
                    "status": "in_progress" if IN_PROGRESS.search(clean) else "completed" if years else None,
                    "year": re.search(r"\b(?:19|20)\d{2}\b", clean).group(0) if years else None, "raw": clean})
    return out


def _list_items(lines: list[str]) -> list[str]:
    items: list[str] = []
    for line in lines:
        body = BULLET.sub("", line)
        parts = re.split(r"\s*[,;|•]\s*", body) if len(body) < 200 else [body]
        items.extend(p.strip() for p in parts if 1 < len(p.strip()) <= 200)
    return list(dict.fromkeys(items))


def parse_rules(text: str) -> dict:
    sec = split_sections(text)
    experience = parse_experience(sec.get("experience", []))
    # Interests are things the person wants to work on, not evidence of skill: keep them out of skill detection
    evidence_text = "\n".join(line for key, lines in sec.items() if key != "interests" for line in lines)
    terms = find_terms(evidence_text)
    skills = [{"name": n, "category": v["category"], "evidence": v["evidence"]} for n, v in terms.items()
              if v["category"] != "tool"]
    tools = [n for n, v in terms.items() if v["category"] == "tool"]
    # Skills the person listed explicitly that the taxonomy does not know are kept, with the list as evidence
    known = {s["name"].lower() for s in skills} | {t.lower() for t in tools}
    for item in _list_items(sec.get("skills", [])):
        if item.lower() not in known and len(item) <= 60:
            skills.append({"name": item, "category": "listed", "evidence": f"Skills section: {item}"})
    warnings = ["Parsed with on-server rules. Please review every field; nothing was added that is not in your CV."]
    if not sec.get("experience"):
        warnings.append("No experience section heading was found.")
    if not sec.get("education"):
        warnings.append("No education section heading was found.")
    email = EMAIL.search(text)
    return {
        "full_name": _guess_name(sec.get("header", [])),
        "email": email.group(0) if email else None,
        "summary": " ".join(sec.get("summary", []))[:2000] or None,
        "education": parse_education(sec.get("education", [])),
        "experience": experience,
        "years_experience": total_years(experience),
        "skills": skills,
        "tools": list(dict.fromkeys(tools + [t for t in _list_items(sec.get("tools", [])) if len(t) <= 40])),
        "certifications": [{"name": c} for c in _list_items(sec.get("certifications", []))],
        "projects": [{"name": p} for p in _list_items(sec.get("projects", []))],
        "achievements": _list_items(sec.get("achievements", [])),
        "languages": _list_items(sec.get("languages", [])),
        "interests": _list_items(sec.get("interests", [])),
        "sectors": sorted({s for v in terms.values() for s in v["sectors"]}),
        "interest_terms": sorted(set(find_terms("\n".join(sec.get("interests", [])))) - set(terms)),
        "warnings": warnings,
    }
