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
| `app/models/` | 26 tables, see DATABASE_SCHEMA.md |
| `app/integrations/catalog.py` | The source registry: every source, its access method, required credentials and why blocked sources are blocked |
| `app/integrations/status.py` | Computes each source's status from code + env. A source is never "integrated" unless its connector exists and its keys are set |
| `app/integrations/sources/` | One connector per source, all implementing the same `fetch(query) -> list[RawJob]` interface (Phase 6) |
| `app/agents/` | The eight agents (Phase 5) |
| `app/services/` | Business logic used by routes, agents and workers |
| `app/workers/` | Celery app and tasks (Phase 10) |

## Agents

| Agent | Inputs | Output | Uses Claude? |
|---|---|---|---|
| 1. Global Job Discovery | Queries, categories, enabled sources | Normalised `RawJob` rows upserted into `jobs` | Only to extract fields from unstructured career pages |
| 2. Carbon & Sustainability Specialist | Job text | `categories`, `relevance_score`, recognised standards (VM0042, ISO 14064, BRSR, CSRD…) | Rules + taxonomy first; Claude for ambiguous postings |
| 3. Remote Job Specialist | Location text, description | `work_arrangement`, `remote_scope`, `eligible_countries/regions`, `india_eligible`, evidence sentence | Rules first; Claude for ambiguous phrasing |
| 4. Job Verification | Job URL, apply URL | `job_verifications` row with HTTP status, signals and status | No |
| 5. CV & Candidate Matching | Profile, job, weights | `job_matches` row with components, matching/missing skills | Optional explanation |
| 6. Recruiter Discovery | Company | `recruiters` rows from public pages only, each with `source_url` | Extraction only |
| 7. Career Intelligence | Jobs + matches in DB | Trends, skill demand, gaps, recommendations | Summary writing |
| 8. Application Assistant | Profile + job | Drafts (CV, cover letter, emails, interview prep). Never sends anything | Yes |

Every agent run writes an `agent_runs` row (status, inputs, counts, tokens, errors) for the admin panel.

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
