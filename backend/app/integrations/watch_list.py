"""Organisations from Abhi's brief that GreenHire watches, whether or not they are hiring.

Only names come from the brief. Category tags are GreenHire's own labels for filtering and ranking, not claims
about the organisation. Websites are starting points marked unverified until the research agent loads them and
finds the organisation's name there. Descriptions, careers pages and job boards are filled only by research,
always with the page they came from.
"""
WATCH_LIST: list[dict] = [
    {"name": "Varaha", "categories": ["agriculture", "carbon"], "website": "https://www.varaha.ag"},
    {"name": "South Pole", "categories": ["carbon", "consulting"], "website": "https://www.southpole.com"},
    {"name": "Climate Impact X", "categories": ["carbon"], "website": "https://climateimpactx.com"},
    {"name": "Indigo Ag", "categories": ["agriculture", "carbon"], "website": "https://www.indigoag.com"},
    {"name": "Boomitra", "categories": ["agriculture", "carbon", "mrv"], "website": "https://boomitra.com"},
    {"name": "EKI Energy Services", "categories": ["carbon"], "website": "https://enkingint.org"},
    {"name": "SustainCERT", "categories": ["carbon", "mrv"], "website": "https://www.sustain-cert.com"},
    {"name": "Abatable", "categories": ["carbon"], "website": "https://www.abatable.com"},
    {"name": "Sylvera", "categories": ["carbon", "mrv"], "website": "https://www.sylvera.com"},
    {"name": "BeZero Carbon", "categories": ["carbon"], "website": "https://bezerocarbon.com"},
    {"name": "Watershed", "categories": ["carbon_accounting"], "website": "https://watershed.com"},
    {"name": "Persefoni", "categories": ["carbon_accounting", "esg"], "website": "https://www.persefoni.com"},
    {"name": "Carbon Direct", "categories": ["cdr", "carbon"], "website": "https://www.carbon-direct.com"},
    {"name": "Terrascope", "categories": ["carbon_accounting"], "website": "https://www.terrascope.com"},
    {"name": "Charm Industrial", "categories": ["cdr", "biochar"], "website": "https://charmindustrial.com"},
    {"name": "Puro.earth", "categories": ["cdr", "carbon"], "website": "https://puro.earth"},
    {"name": "Isometric", "categories": ["cdr", "mrv"], "website": "https://isometric.com"},
    {"name": "Microsoft Climate Innovation Fund", "categories": ["climate_finance"], "website": None},
    {"name": "ClimatePartner", "categories": ["carbon", "consulting"], "website": "https://www.climatepartner.com"},
    {"name": "Plan Vivo", "categories": ["carbon", "nbs"], "website": "https://www.planvivo.org"},
    {"name": "Verra", "categories": ["carbon"], "website": "https://verra.org"},
    {"name": "Gold Standard", "categories": ["carbon"], "website": "https://www.goldstandard.org"},
]
