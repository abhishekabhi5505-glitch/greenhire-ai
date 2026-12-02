# Acceptance criteria and test results

Checked on 2026-12-02 against the `phase-12-hardening` branch. Each criterion has a browser check in
`frontend/e2e/full-workflow.e2e.js` (`npm run test:e2e:full`). That test plays one person's whole journey and
deletes its test account at the end. Backend tests back up each check.

| # | Criterion | Result | How it was checked |
|---|---|---|---|
| 1 | The frontend and backend run successfully | Pass | The landing page loads, and `/api/v1/health` reports the database, pgvector and Redis as ok. The Docker images were also built and started in production mode (see DEPLOYMENT.md, section 4) |
| 2 | Users can register and log in | Pass | Registered, logged out and logged back in through the forms. `tests/test_auth.py` covers weak passwords, duplicate emails, identical errors for a wrong password and an unknown user, and rate limits |
| 3 | Users can upload and analyse CVs | Pass | Uploaded a PDF. The skills were parsed, each with the CV line it came from, then applied to a profile, and the CV check ran. `tests/test_cv_profiles.py` covers PDF, DOCX and TXT, bad files, macro DOCX, size limits and scanned PDFs |
| 4 | Job sources can be connected | Pass | An admin enabled Himalayas in the source registry. The API connections page shows every provider's status. SerpAPI's live check passed with the real key and reported 239 searches left |
| 5 | Real job discovery works through at least one configured source | Pass | Himalayas returned 123 real listings in 8 requests: 84 already stored and 39 skipped as not climate-related. Earlier runs stored the 230+ jobs in the database from Himalayas, Remote OK, We Work Remotely, Jobicy, Arbeitnow, employer ATS boards and Google Jobs through SerpAPI |
| 6 | Search and filters work | Pass | A Boolean search plus the "Open to India" filter narrowed 231 jobs. `tests/test_jobs.py` covers every filter and the query parser |
| 7 | Job listings have original source links | Pass | The job detail page's "Apply on original site" goes to the employer's or board's own URL. Ingestion rejects any job without a source URL |
| 8 | Job verification works | Pass | "Check now" ran a verification and stored its evidence |
| 9 | CV matching works | Pass | A 64/100 match score with a six-part breakdown, and "sort by match" orders jobs by score |
| 10 | Saved jobs and application tracking work | Pass | Tracked a job, then moved it to Applied on the board, which set a follow-up date |
| 11 | Scheduled discovery works | Pass | A daily schedule's "Run now" discovered, linked duplicates, verified, scored and finished. Celery beat runs due schedules every 5 minutes; this was checked in Phase 10 by letting beat fire on its own |
| 12 | Notifications work through at least one configured channel | Pass (in-app) | The scheduled run produced the notification "N new jobs match your profile". Email is built and tested with mocks, and sends once `SMTP_FROM` plus Resend or SMTP are set |
| 13 | The application is responsive | Pass | No page overflows sideways at 390 px. The pages checked were overview, jobs, applications, toolkit, notifications, settings, companies, assistant and every admin tab |
| 14 | Security and data isolation tests pass | Pass | `tests/test_security.py` (102 checks, listed below). In the browser, a second account gets "not found" for the first account's application |
| 15 | Setup and deployment instructions are complete | Pass | README (local setup, Docker, tests), DEPLOYMENT.md (Vercel, Render, Docker). `tests/test_deployment.py` checks that every setting is in `.env.example` with no secret values, that `.env` is ignored by git and Docker, that both containers run as non-root, and that compose starts all six services |

Backend: 280 tests pass, and ruff is clean. Frontend: TypeScript, ESLint and `next build` are clean.

## Security checks (`backend/tests/test_security.py`)

The route lists come from the app itself, so a new route is covered as soon as it exists.

- **Every private route needs a session.** All 90 of them return 401 with no session or with a junk token. Only health, register, login and logout are public, and a test fails if that list changes.
- **Every admin route refuses a normal user.** All 24 return 403.
- **Every write through a cookie session needs the `X-GreenHire-Client` header.** This is the CSRF guard.
- **Forged tokens are refused.** That covers a wrong key, an expired token, a wrong issuer, `alg: none`, and a deleted user.
- **One user can never reach another user's data.** Another account gets 404 on 24 operations across profiles, CVs, applications, documents, schedules, saved searches and notifications. It is 404, not 403, so the response does not even confirm that the id exists. Another user's profile or card also can't be pulled into your drafts or fit checks, and lists never include it.
- **Deleting an account removes everything it owned.**
- **No password hashes or API keys appear in any response.** This was checked with every secret set to a marker value.
- **Hostile search input is harmless.** SQL-looking strings, script tags and unbalanced brackets either return results or a 422, and the jobs table is untouched.
- **CORS only allows the configured origins.** The session cookie is HttpOnly and SameSite=Lax, and Secure in production.
- **Production refuses to start with the default `JWT_SECRET`.**

Other controls already in place:
- argon2 password hashing
- rate limits on sign-in, chat, drafts, uploads, admin checks and reprocessing
- upload type, size and macro checks
- an audit log for sign-ins, deletions and admin changes
- unhandled errors return a generic message and are stored for admins
- API docs are off in production

## Performance (`backend/scripts/perf_check.py`, 20,000 synthetic jobs)

| Call | Before | After |
|---|---|---|
| Jobs sorted by match, scores already stored | 2.9 s | 0.15 s |
| Jobs sorted by match, first time (scores 20,000 jobs) | 60 s | 7 s |
| Jobs, newest first | 63 ms | 42 ms |
| Boolean search / filters | 20 to 30 ms | same |
| Search sorted by relevance | 270 ms | same |
| Dashboard overview / breakdowns | 20 to 50 ms | same |

The changes behind these numbers:
- "Sort by match" now finds the jobs whose score is missing or out of date in one query, instead of loading every job on every request.
- New scores are written in bulk.
- The profile's sector classification, which is the same for every job, is computed once instead of 20,000 times.
- An extra lookup per score was removed.

Ranking by relevance stays at about 0.3 s because Postgres ranks every matching row. A stored `tsvector` column would speed it up if the job table grows far past 20,000.

## Known limits

- **Email alerts.** These need `SMTP_FROM` plus `RESEND_API_KEY` or SMTP settings. Until then, notifications are in-app only.
- **Claude features.** These need `ANTHROPIC_API_KEY`: CV parsing by Claude, polished drafts and the assistant's Claude mode. Without the key, the rule-based versions are used.
- **Key-gated sources.** Tavily site search, Adzuna and ReliefWeb are built but wait for their keys.
- **Blocked sites.** Sites that block bots cannot be verified directly; their jobs stay "open, not yet verified" unless their source API still lists them.
