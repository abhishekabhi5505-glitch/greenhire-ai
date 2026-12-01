# Deployment guide

Target setup: **Vercel** (frontend), **Render or Railway** (API + Celery worker + beat), **Supabase or any managed PostgreSQL with pgvector**, **managed Redis** (Upstash, Render Redis, Railway Redis).

## 1. Database
1. Create a Postgres 16 database. On Supabase, pgvector is available; the first migration runs `CREATE EXTENSION IF NOT EXISTS vector`.
2. Note the connection string in SQLAlchemy form: `postgresql+psycopg://USER:PASSWORD@HOST:5432/DB`.

## 2. Backend (Render example)
1. New Web Service from the repo, root directory `backend`, runtime Docker (uses `backend/Dockerfile`).
2. Environment: copy every variable from `.env.example` that you use. Set `ENVIRONMENT=production`, a long random `JWT_SECRET`, `SECRETS_ENCRYPTION_KEY`, `DATABASE_URL`, `REDIS_URL`, and `CORS_ORIGINS=["https://your-frontend.vercel.app"]`.
3. The container runs `alembic upgrade head` before starting uvicorn.
4. Health check path: `/api/v1/health`.
5. Phase 10 adds two background workers from the same image:
   `celery -A app.workers.celery_app worker -l info` and `celery -A app.workers.celery_app beat -l info`.
6. Attach a persistent disk at `/app/storage/uploads` for CV files (or switch to S3-compatible storage).

## 3. Frontend (Vercel)
1. Import the repo, root directory `frontend`, framework Next.js.
2. Set `NEXT_PUBLIC_API_URL=https://your-api.onrender.com/api/v1`.
3. Deploy. No secrets belong in the frontend.

## 4. After deploy
* Open `/admin` to confirm which sources are live and which are waiting for keys.
* `GET /api/v1/health` should return `"status":"ok"`.
