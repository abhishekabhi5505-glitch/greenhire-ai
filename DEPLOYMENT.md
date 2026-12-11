# Deployment guide

**Free and serverless: Vercel + Neon + Upstash.** No card and nothing running all day. The website and the API are
two Vercel projects, Neon holds the database, and Upstash QStash replaces the Celery worker and beat. Follow
[docs/DEPLOY_SERVERLESS.md](docs/DEPLOY_SERVERLESS.md).

**Easiest path: Render.** `render.yaml` is a free Blueprint (no card: one service runs the website and API
together). `render.paid.yaml` is the always-on version, with the worker and scheduler inside the API. Follow [docs/DEPLOY_RENDER.md](docs/DEPLOY_RENDER.md). The rest of
this page covers other setups.

Target setup: **Vercel** (frontend), **Render or Railway** (API + Celery worker + beat), **Supabase or any managed PostgreSQL with pgvector**, **managed Redis** (Upstash, Render Redis, Railway Redis).

## 1. Database
1. Create a Postgres 16 database. On Supabase, pgvector is available; the first migration runs `CREATE EXTENSION IF NOT EXISTS vector`.
2. Note the connection string in SQLAlchemy form: `postgresql+psycopg://USER:PASSWORD@HOST:5432/DB`.

## 2. Backend (Render example)
1. New Web Service from the repo, root directory `backend`, runtime Docker (uses `backend/Dockerfile`).
2. Environment: copy every variable from `.env.example` that you use. Set `ENVIRONMENT=production` (the API refuses to start with the default `JWT_SECRET`), a long random `JWT_SECRET`, `ADMIN_EMAILS=["you@example.com"]`, `DATABASE_URL`, `REDIS_URL`, and `CORS_ORIGINS=["https://your-frontend.vercel.app"]` (only needed for direct API clients, since the app proxies through Next.js).
3. The container runs `alembic upgrade head` before starting uvicorn, as a non-root user. In production the interactive API docs at `/api/docs` are off (set `API_DOCS_IN_PRODUCTION=true` to turn them on), the session cookie is `Secure`, and responses carry HSTS.
4. Health check path: `/api/v1/health`.
5. Add two Background Workers from the same image and environment:
   * worker: `celery -A app.workers.celery_app worker -l info --concurrency=2`
   * beat (exactly one instance): `celery -A app.workers.celery_app beat -l info --schedule /tmp/celerybeat-schedule`

   Beat enqueues two tasks: `greenhire.tick` every 5 minutes (runs users' schedules that are due) and `greenhire.alerts` every hour (follow-ups, deadlines, saved searches). Without the worker and beat, schedules never run; "Run now" still works because the API runs it itself.
6. Email alerts (optional): set `SMTP_FROM` plus either `RESEND_API_KEY`, or `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`. Set `FRONTEND_URL` so links in emails point at your site.
7. Attach a persistent disk at `/app/storage/uploads` for CV files (or switch to S3-compatible storage).

## 3. Frontend (Vercel)
1. Import the repo, root directory `frontend`, framework Next.js.
2. Set `BACKEND_URL=https://your-api.onrender.com` (server-side only). It is read when the app is built, so redeploy after changing it. The browser calls `/api/v1/*` on the Vercel domain and Next.js forwards it, so the session cookie stays first-party.
3. Deploy. No secrets belong in the frontend.

## 4. Everything in Docker instead

`docker compose up --build` starts the database, Redis, API, worker, beat and frontend. For a server, put `ENVIRONMENT=production` and a strong `JWT_SECRET` in `.env`, keep port 5432 and 6379 closed to the internet (remove their `ports:` lines), and put a TLS proxy (Caddy, nginx or your host's load balancer) in front of port 3000. The frontend image bakes in `BACKEND_URL=http://backend:8000` from the compose file.

Checked on 2026-12-02: both images build, the API and worker start in production mode against pgvector 0.8 and Redis 7, run as non-root users, refuse the default `JWT_SECRET`, hide `/api/docs`, set a `Secure` cookie and HSTS, and the frontend proxies `/api/v1` to the API.

## 5. After deploy
* Open `/admin/integrations` to see which keys are set and run a connection check; set usage limits for paid providers (for example SerpAPI's monthly searches). Open `/admin/sources` to see which sources are live.
* `/admin` shows database, Redis and background-worker health. If the last hourly alerts run is more than two hours old, the worker or beat is not running.
* `GET /api/v1/health` should return `"status":"ok"`.
* Run the full browser journey against the new site: `E2E_BASE_URL=https://your-site E2E_ADMIN_EMAIL=... E2E_ADMIN_PASSWORD=... npm run test:e2e:full` (it creates a test account and deletes it at the end).
