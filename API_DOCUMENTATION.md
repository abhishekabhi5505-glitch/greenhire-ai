# API documentation

Base URL: `/api/v1`. Interactive docs (OpenAPI / Swagger) are served at `/api/docs` and the schema at `/api/openapi.json`.
This file lists endpoints as they ship; it is updated at the end of every phase.

## Phase 1

### `GET /health`
Checks the database (and pgvector version), Redis, and which external services have credentials configured. Never returns secret values.

```json
{"status":"ok","environment":"development",
 "checks":{"database":{"ok":true,"pgvector":"0.6.0"},"redis":{"ok":true}},
 "integrations_configured":{"anthropic":false,"tavily":false,"serpapi":false,"reliefweb":false,
   "adzuna":false,"supabase_auth":false,"email_smtp":false,"email_resend":false}}
```

### `GET /sources`
Returns the source registry, synced from `app/integrations/catalog.py` and the current environment.

| Field | Meaning |
|---|---|
| `status` | `fully_integrated`, `partially_integrated`, `awaiting_credentials`, `unavailable`, `temporarily_failing` |
| `status_reason` | Plain-language reason, e.g. which variable to set or why the site cannot be accessed |
| `enabled` | Whether discovery runs use it. Unusable sources are always disabled |
| `credential_env_vars` | Environment variables the source needs |

## Planned (by phase)

| Phase | Endpoints |
|---|---|
| 2 | `GET /stats/overview`, `GET /stats/breakdown?by=country|industry|arrangement|source|experience|posted|application_status` |
| 3 | `POST /auth/register`, `POST /auth/login`, `GET /auth/me`, `DELETE /me` |
| 4 | `POST /cvs` (multipart), `GET /cvs`, `DELETE /cvs/{id}`, `GET/POST/PATCH/DELETE /profiles` |
| 5 | `POST /assistant/chat`, `GET /agents/runs` |
| 6 | `GET /jobs` (filters + Boolean `q`), `GET /jobs/{id}`, `POST /discovery/run`, `PATCH /sources/{key}` (admin) |
| 7 | `POST /jobs/{id}/verify`, `GET /jobs/{id}/match`, `PUT /me/weights` |
| 8 | `GET /companies`, `GET /companies/potential`, `GET /recruiters` |
| 9 | `GET/POST/PATCH /applications`, `POST /toolkit/{tool}` |
| 10 | `GET/POST/PATCH /schedules`, `GET /notifications`, `POST /notifications/{id}/read` |
| 11 | `/admin/*` |
