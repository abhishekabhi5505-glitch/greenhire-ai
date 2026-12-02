# GreenHire AI: implementation plan

Each phase ends with the app running, tests passing, docs updated, and a list of missing credentials.
"Done" means it works against real data or a clearly labelled test fixture. Nothing is faked in production mode.

| Phase | Scope | Definition of done |
|---|---|---|
| 1. Environment and architecture | Monorepo, data model (26 tables), Alembic migration, FastAPI skeleton, source registry with honest statuses, Next.js shell with all 12 sections, Docker, docs | Both apps run; `/health` reports DB, pgvector, Redis; registry lists every source; tests and lint pass |
| 2. Frontend, navigation, dashboard | Real dashboard endpoints (`/stats/*`) that aggregate DB rows, Recharts charts, job list/table components, job detail page layout, filters UI | Charts render from DB counts (zero states when empty); no hardcoded numbers |
| 3. Backend, DB, auth | Register / login / logout (argon2 + JWT), optional Supabase JWT verification, per-user data isolation, roles (user/admin), rate limiting, audit log, account deletion | Auth and isolation tests pass; user A can never read user B's data |
| 4. CV parsing and profiles | Upload PDF/DOCX/TXT with type and size validation, PyMuPDF / python-docx extraction, rule-based parser, Claude structured parser only with consent, multiple profiles, editable demo profile | Uploading a real CV fills a profile; nothing invented; delete removes file and rows |
| 5. Multi-agent system | Agent runtime with run logging (agent_runs), tool calling against our own DB, Specialist (sector taxonomy), Remote (eligibility), Career Intelligence, Application Assistant, AI Career Assistant chat | Chat answers only from DB / connected sources with links; refuses to invent |
| 6. Search and job sources | Connectors: Remote OK, WWR RSS, Remotive, Himalayas, Jobicy, Arbeitnow, Greenhouse/Lever/Ashby employer boards, Adzuna, ReliefWeb, SerpAPI Google Jobs, Tavily site search. Normalisation, Boolean query parser, filters | Real jobs land in the DB from at least the keyless sources; key-gated sources show "Awaiting API credentials" |
| 7. Verification, dedupe, matching | HTTP + content verification with evidence, status rules, URL normalisation + content hash + fuzzy title/company dedupe, job history, transparent 0 to 100 scoring with editable weights, embeddings | Every status is backed by a stored verification record |
| 8. Companies and recruiters | Company DB seeded from the watch list, ATS detection, Potential Employers ranking, recruiter discovery from public pages only (source URL mandatory, never guessed) | Every contact has a source link and a verification flag |
| 9. Tracker and toolkit | Kanban with drag and drop, history, notes, follow-ups, documents; CV analyser, ATS checker, tailored CV, cover letter, recruiter email, LinkedIn note, interview prep, skill gaps, roadmap; PDF/DOCX export | Generated documents only use facts from the profile |
| 10. Notifications and scheduling | Celery worker + beat, user schedules (3h/6h/12h/daily/weekly), quota and rate-limit aware runs, in-app notification centre, SMTP/Resend email, saved-search alerts | A scheduled run discovers, verifies, matches and notifies end to end |
| 11. Admin and monitoring | Users, sources (enable/disable), API connections and quotas, agent runs and failures, reprocess jobs, duplicates, DB health, AI model config, error log | Admin actions are permission checked and audited |
| 12. Test, debug, optimise | Full E2E workflow test (Playwright), security tests, performance pass, deployment guide verified | All 15 acceptance criteria checked off: see ACCEPTANCE.md |

## Key decisions

* **No scraping of portals that forbid it.** LinkedIn, Indeed, Glassdoor, Wellfound, Naukri, Foundit, TimesJobs, Shine, iimjobs, Cutshort and Apna have no permitted public API. They are marked *Unavailable*, and their listings are reached through SerpAPI's Google Jobs engine when a key is configured.
* **Auth:** built-in email + password auth (argon2 hashes, short-lived JWT) works with zero external setup. If `SUPABASE_*` is set, Supabase-issued JWTs are accepted instead. Same user table either way.
* **Embeddings:** Anthropic has no embeddings endpoint. Default is a local ONNX model (384 dims, no data leaves the server); Voyage AI is an optional swap.
* **Matching is explainable first.** The score is computed from deterministic components using the user's weights. Claude adds a written explanation and recommendations only when a key and consent exist.
* **CV privacy:** CV text goes to Claude only after the user ticks an explicit consent box. Without consent, rule-based parsing is used.
* **Etiquette:** every connector has a per-source rate limit (Redis token bucket), sends an identifying User-Agent, and career-page fetches check robots.txt.
