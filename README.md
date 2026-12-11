# GreenHire AI

A job discovery and career intelligence platform for sustainability, ESG, carbon markets, CDR and climate roles worldwide.
It finds jobs from permitted sources, verifies them, labels remote eligibility honestly (including "open to India"), and scores each job against your CV with a breakdown you can inspect.

**Status: all 12 phases complete.** Every acceptance criterion is checked, with evidence, in [docs/ACCEPTANCE.md](docs/ACCEPTANCE.md). See [docs/IMPLEMENTATION_PLAN.md](docs/IMPLEMENTATION_PLAN.md) for what each phase delivers.

| Works now | Not built yet |
|---|---|
| Backend with health checks (DB, pgvector, Redis, configured services) | |
| Job discovery from permitted sources: Himalayas, Remote OK, We Work Remotely, Jobicy, Arbeitnow and 9 verified climate-company ATS boards (Greenhouse, Lever, Ashby), with dedupe and change history | Google Jobs, Tavily site search, Adzuna and ReliefWeb are built but need keys |
| Job search with Boolean queries and filters (sector, arrangement, open to India, date, source, salary disclosed); Remote, Carbon and ESG pages; job detail with label evidence and a fit check | |
| Verification with stored evidence (open, closing soon, expired, removed), warning flags, a "Check now" button; cross-source duplicate linking | Pages on sites that block bots stay unverified unless their source API still lists them |
| Match score from 0 to 100 on every job, with a breakdown in six parts and your weights; sort by best match | Embeddings and AI-written explanations (need an embeddings provider and `ANTHROPIC_API_KEY`) |
| Company database: your 22-organisation watch list plus every employer found in job listings; research that checks websites and finds careers pages and job boards, citing each page; Potential Employers ranked for your profile, including organisations with no open roles | Facts on sites that block bots stay unchecked |
| Recruiter contacts published by employers (from job postings), each with its source link; never guessed | Few postings name a contact, so this list grows slowly |
| Application tracker: a Kanban board with drag and drop (and a stage menu for keyboard and phone), history, notes, follow-up dates, recruiter details and the contacts the employer published | |
| Toolkit: CV analyser, ATS keyword check, tailored CV, cover letter, recruiter email, LinkedIn note, interview prep and a 90-day roadmap; edit, copy and download as DOCX, PDF or text. Drafts use only facts from your profile and are never sent | Claude polish of letters and notes needs `ANTHROPIC_API_KEY` and your consent |
| Scheduled runs (every 3, 6 or 12 hours, daily or weekly in your time zone) that discover, link duplicates, verify, score and notify you about matches above your threshold; Celery worker and beat | Needs the worker and beat running (Docker Compose starts them) |
| Notification centre with unread badge; follow-up, deadline and saved-search alerts, each sent once; "Save search" on every jobs page | Email alerts need `SMTP_FROM` plus Resend or SMTP settings |
| Admin: overview with counts and database, Redis and background-worker health; users (make admin, disable, which signs them out); sources; API connections with live checks (Anthropic, SerpAPI, SMTP), on/off switches and daily or monthly usage limits that pause calls when reached; Claude model choice; agent runs with input and output; reprocess jobs; linked duplicates with "Not a duplicate"; one error log for server errors, failed runs, failing sources and unsent emails; the audit log | Tavily, Adzuna, ReliefWeb and Himalayas have no free check call, so their next run shows whether a key works |
| Agents with a run log: Specialist (sector tags with evidence), Remote (where a job can be done from, incl. "open to India"), Career Intelligence (skill gaps from stored jobs), Application Assistant (fit checklist) | |
| AI Career Assistant: answers only from GreenHire data with real links; plain search mode without a key | Claude answers need `ANTHROPIC_API_KEY`; profile use needs consent |
| CV upload (PDF, DOCX, TXT) with file checks, private storage, delete | Claude parsing needs `ANTHROPIC_API_KEY` and your consent |
| CV parsing with a climate/ESG skill taxonomy; every skill links to the CV line it came from | |
| Profiles: build from a CV, edit everything, demo profile, default profile, delete | |
| Overview dashboard: 13 live counters and 7 charts, each with a table view, all counted from the database | |
| Sign up, log in, log out, delete account; httpOnly session cookie, CSRF guard, rate limiting, audit log | |
| Settings: name, AI-processing consent, matching weights (must total 100), account deletion | |
| Full 27-table data model with migrations | |
| Source registry: 51 sources with honest status and reasons | |
| Frontend shell: landing page, all 12 sections, light and dark mode, mobile menu | Pages for unbuilt features say so plainly and show no fake data |

## Stack

Next.js 15 · React 19 · TypeScript · Tailwind CSS 4 · Recharts · FastAPI · SQLAlchemy 2 · Alembic · PostgreSQL 16 + pgvector · Redis · Celery · Anthropic Claude API

## Local development

Prerequisites: Python 3.12+, [uv](https://docs.astral.sh/uv/), Node 22+, PostgreSQL 16 with pgvector, Redis 7. Or just Docker.

### Option A: Docker

```bash
cp .env.example .env          # fill in what you have; everything is optional for Phase 1
docker compose up --build
# frontend http://localhost:3000   API docs http://localhost:8000/api/docs (development only)
```

### Option B: run services yourself

```bash
# Database (once)
createuser -s greenhire && psql -c "ALTER USER greenhire PASSWORD 'greenhire'"
createdb -O greenhire greenhire && createdb -O greenhire greenhire_test

# Backend
cd backend
cp ../.env.example .env
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app --reload --port 8000

# Scheduled runs and alerts (two more terminals, in backend/)
uv run celery -A app.workers.celery_app worker --loglevel=info
uv run celery -A app.workers.celery_app beat --loglevel=info

# Frontend (new terminal)
cd frontend
cp .env.example .env.local   # BACKEND_URL=http://localhost:8000
npm install
npm run dev
```

### Tests and lint

```bash
cd backend && uv run pytest && uv run ruff check app tests scripts
# performance check on 20,000 synthetic jobs in a separate *_perf database (see the script's header)
cd backend && PYTHONPATH=. uv run python scripts/perf_check.py --jobs 20000
cd frontend && npm run lint && npm run build
# browser end-to-end test (needs both apps running)
cd frontend && npm run test:e2e   # auth, settings, CV upload and profile editor
cd frontend && npm run test:e2e:assistant   # needs jobs in the DB (or ENVIRONMENT=test with fixture jobs)
cd frontend && npm run test:e2e:companies   # Potential Employers, company pages, recruiters (needs jobs)
cd frontend && npm run test:e2e:notifications  # saved search, schedule, a real scheduled run and its alert (needs source access, a few minutes)
cd frontend && npm run test:e2e:tracker     # board drag and drop, history, drafts, export, CV and ATS check (needs jobs)
cd frontend && npm run test:e2e:jobs        # needs jobs in the DB; set E2E_ADMIN_EMAIL/E2E_ADMIN_PASSWORD to check admin controls
cd frontend && npm run test:e2e:full        # the whole journey, one acceptance criterion per step (needs an admin account and source access, ~4 min)
cd frontend && npm run test:e2e:admin       # admin pages; set E2E_ADMIN_EMAIL/E2E_ADMIN_PASSWORD (the email must be in ADMIN_EMAILS)
```

## Credentials

Nothing is required to run Phase 1. These unlock features as they are built:

| Variable | Unlocks | Where to get it |
|---|---|---|
| `ANTHROPIC_API_KEY` | AI parsing, explanations, assistant, document generation | console.anthropic.com |
| `SERPAPI_API_KEY` | Google Jobs (covers LinkedIn, Indeed, Naukri listings syndicated to Google) | serpapi.com |
| `TAVILY_API_KEY` | Career pages, climate boards and NGO sites through site search | tavily.com |
| `ADZUNA_APP_ID`, `ADZUNA_APP_KEY` | Adzuna job search, including India | developer.adzuna.com |
| `RELIEFWEB_APPNAME` | ReliefWeb jobs API (needs approval) | apidoc.reliefweb.int |
| `HIMALAYAS_API_KEY` | Optional: higher Himalayas rate limit (works without it) | himalayas.app |
| `SMTP_*` or `RESEND_API_KEY` | Email notifications | your mail provider / resend.com |
| `SUPABASE_*` | Optional: Supabase Auth instead of built-in auth | supabase.com |

## Getting jobs in

Log in with an account listed in `ADMIN_EMAILS`, open **Admin**, then **Sources**, and press **Run discovery on all enabled sources** (or `POST /api/v1/discovery/run`). The keyless sources work straight away. Remotive is off by default: its terms forbid showing its jobs behind a sign-up, and GreenHire needs a login.

## Docs

[ARCHITECTURE.md](ARCHITECTURE.md) · [Acceptance and test results](docs/ACCEPTANCE.md) · [DATABASE_SCHEMA.md](DATABASE_SCHEMA.md) · [API_DOCUMENTATION.md](API_DOCUMENTATION.md) · [DEPLOYMENT.md](DEPLOYMENT.md) · [Put it online free and serverless](docs/DEPLOY_SERVERLESS.md) · [Put it online with Render](docs/DEPLOY_RENDER.md) · [Implementation plan](docs/IMPLEMENTATION_PLAN.md)
