"""Climate employers whose public ATS job boards GreenHire reads.

Every entry was checked on 2026-12-01: the board API answered with jobs and the postings belonged to this
employer. Slugs that answered but belonged to a different company were left out. The company database in
Phase 8 extends this list; admins can add boards through the source config ("boards").
"""
BOARDS: list[dict] = [
    {"ats": "ashby", "slug": "watershed", "company": "Watershed", "sector": "carbon_accounting"},
    {"ats": "ashby", "slug": "sylvera", "company": "Sylvera", "sector": "carbon"},
    {"ats": "ashby", "slug": "sweep", "company": "Sweep", "sector": "carbon_accounting"},
    {"ats": "ashby", "slug": "heirloomcarbon", "company": "Heirloom", "sector": "cdr"},
    {"ats": "ashby", "slug": "isometric", "company": "Isometric", "sector": "cdr"},
    {"ats": "ashby", "slug": "ostrom", "company": "Ostrom", "sector": "renewable_energy"},
    {"ats": "greenhouse", "slug": "carbondirect", "company": "Carbon Direct", "sector": "cdr"},
    {"ats": "greenhouse", "slug": "pivotbio", "company": "Pivot Bio", "sector": "agriculture"},
    {"ats": "lever", "slug": "charmindustrial", "company": "Charm Industrial", "sector": "cdr"},
]
