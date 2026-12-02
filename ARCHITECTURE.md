# Architecture

```
            ┌──────────────────────────── Next.js 15 (frontend/) ─────────────────────────────┐
 browser ──▶│ Landing · Overview · Discover · Remote · Carbon · ESG · Companies · Recruiters  │
            │ Applications · Toolkit · Assistant · Notifications · Settings · Admin            │
            └───────────────────────────────┬─────────────────────────────────────────────────┘
                                            │ REST /api/v1 (JWT)   no API keys in the browser
            ┌───────────────────────────────▼─────────────────────────────────────────────────┐
            │ FastAPI (backend/app)                                                            │
            │  api/routes ─▶ services ─▶ agents ─▶ integrations/sources (connectors)           │
            │                     │            └─▶ Anthropic Claude (tool calling, structured)   │
            │                     ▼                                                            │
            │                SQLAlchemy 2 ──▶ PostgreSQL 16 + pgvector                         │
            └───────────────────────────────┬─────────────────────────────────────────────────┘
                                            │ Celery tasks (Phase 10)
                              Redis ◀──── worker + beat (scheduled discovery, verification, email)
```

## Backend layout

| Path | Responsibility |
|---|---|
| `app/core/config.py` | Typed settings from environment variables. No secrets in code. |
| `app/db/` | Engine, session, declarative base with naming conventions and timestamps |
| `app/models/` | 27 tables, see DATABASE_SCHEMA.md |
| `app/integrations/catalog.py` | The source registry: every source, its access method, required credentials and why blocked sources are blocked |
| `app/integrations/status.py` | Computes each source's status from code + env. A source is never "integrated" unless its connector exists and its keys are set |
| `app/integrations/sources/` | One connector per source, all implementing `fetch(query) -> list[RawJob]`. Shared HTTP client with a named user agent, timeouts, Redis pacing per host and robots.txt checks (`integrations/http.py`) |
| `app/services/ingest.py` | Normalises URLs and titles, hashes content, skips non-climate jobs from general boards, upserts with change history and links exact duplicates |
| `app/services/discovery.py` | Runs sources (all or chosen), respects minimum intervals, records source health and an `agent_runs` row per source |
| `app/services/companies.py`, `agents/company_research.py` | Company database, Potential Employers ranking, and research that stores each fact with its source page |
| `app/services/applications.py`, `agents/toolkit.py`, `services/export.py` | Application tracker with history, the CV analyser, ATS check, drafts and roadmap, and DOCX/PDF export |
| `app/services/boolean_query.py` | Parses Boolean search into a Postgres `tsquery` |
| `app/agents/` | The eight agents (Phase 5) |
| `app/services/` | Business logic used by routes, agents and workers |
| `app/workers/celery_app.py` | Celery worker and beat: `greenhire.tick` every 5 minutes runs due schedules (with a Redis lock per schedule), `greenhire.alerts` hourly |
| `app/services/integrations.py`, `services/ai_settings.py` | External providers: configured or not (from env), admin on/off switches, usage counted from GreenHire's own records against optional daily or monthly limits, live checks, and the Claude model. Discovery, email and Claude calls all ask these before calling out |
| `app/services/admin.py`, `api/routes/admin.py` | Admin overview, database health, the combined error feed, duplicates and reprocessing. Every admin route needs the admin role and every change is audited. Unhandled server errors are stored in `error_logs` by an exception handler in `main.py`; the client only sees a generic message |
| `app/services/schedules.py`, `services/notify.py` | Scheduled pipeline (discover, dedupe, verify, match, notify), alerts, in-app and email notifications with stored delivery status |

## Agents

| Agent | Inputs | Output | Uses Claude? |
|---|---|---|---|
| 1. Global Job Discovery (`services/discovery.py`, built) | Queries, categories, enabled sources | Normalised `RawJob` rows upserted into `jobs` | Only to extract fields from unstructured career pages |
| 2. Carbon & Sustainability Specialist (`agents/specialist.py`, built) | Job text | `categories`, `relevance_score`, recognised standards (VM0042, ISO 14064, BRSR, CSRD…), the phrases behind each tag | No. Rules + taxonomy |
| 3. Remote Job Specialist (`agents/remote.py`, built) | Location text, description | `work_arrangement`, `remote_scope`, `eligible_countries/regions`, `india_eligible` (true / false / null = unclear), evidence sentence | No. Conservative rules |
| 4. Job Verification (`agents/verification.py`, built) | Job URL, apply URL, source listing time | `job_verifications` row with HTTP status, signals and status | No |
| 5. CV & Candidate Matching (`services/matching.py`, built) | Profile, job, weights | `job_matches` row with six component scores, coverage, matching/missing skills | Not yet (explanations later, with consent) |
| 6. Recruiter Discovery (`agents/recruiters.py`, built) | Company and its stored postings | `recruiters` rows from public pages only, each with `source_url` | No (rules only for now) |
| 7. Career Intelligence (`agents/career.py`, built) | Profile + open jobs in DB | Skill demand and gaps with example job links, suggested searches | No (the assistant can summarise it) |
| 8. Application Assistant (`agents/application.py` fit check, `agents/toolkit.py` toolkit, built) | Profile + job | Fit checklist; CV analyser and ATS keyword check; drafts (tailored CV, cover letter, recruiter email, LinkedIn note, interview prep) built from profile facts only; 90-day roadmap. Never sends anything | Optional polish of letters, emails and notes, with consent; a draft with unsupported figures is discarded |

Every agent run writes an `agent_runs` row (status, inputs, counts, tokens, errors) through `agents/runtime.py`. Failed runs are committed before the error propagates.

The **AI Career Assistant** (`agents/assistant.py`) sits on top: Claude with tools over our own data when a key is set, plain search otherwise. Links in replies are checked against what the tools returned.

## Data-quality rules enforced in code

* `jobs.source_url` is required; jobs without a traceable source are rejected at ingestion.
* `verification_status = verified_open` is only set by the Verification agent with a stored `job_verifications` record.
* `salary_source` distinguishes *disclosed* from *estimated*; the UI never shows an estimate as confirmed.
* `india_eligible` is nullable: *unknown* is shown as unknown, never guessed.
* `recruiters.source_url` is NOT NULL; emails are only stored when seen on a public page.
* `jobs.is_fixture` marks test fixtures; production mode refuses to serve them.

## Frontend

Next.js App Router, TypeScript, Tailwind CSS 4, Recharts, lucide icons, SWR for data fetching, next-themes for light/dark.
Components follow shadcn/ui conventions but are written in-repo (`src/components/ui`) because the shadcn registry was not reachable from the build environment; they can be swapped for generated shadcn components without API changes.
