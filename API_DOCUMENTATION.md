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

## Phase 2: dashboard

Both endpoints need a signed-in user. The job pool is shared; personal figures (saved jobs, applications, high-match) only count the caller's own rows.
Duplicates (`duplicate_of_id` set) are never counted, and test fixtures (`is_fixture`) are excluded outside `ENVIRONMENT=test`.

### `GET /stats/overview`
```json
{"jobs":{"total":0,"new_today":0,"new_this_week":0,"verified_open":0,"remote":0,"hybrid":0,"onsite":0,"high_match":0},
 "me":{"saved_jobs":0,"applications_submitted":0,"interviews":0,"rejections":0,"offers":0},
 "high_match_threshold":80,"generated_at":"2026-12-01T10:00:00Z"}
```
`verified_open` counts *verified open* and *closing soon*. `onsite` includes field-based roles. `high_match` counts jobs scoring 80+ for any of the caller's profiles, excluding expired or removed jobs.

### `GET /stats/breakdown?by=<dimension>&limit=12`
`by` is one of `country`, `industry`, `arrangement`, `source`, `experience`, `posted`, `application_status`. Returns `[{"key": "...", "count": n}]`, largest first. Beyond `limit`, the tail folds into `{"key":"other"}`. `posted` always returns the last 30 days (publication date, or discovery date when the source gives none). `application_status` always returns all ten stages.

## Phase 3: auth and account

Sessions: login and register set an httpOnly, SameSite=Lax cookie (`gh_session`) and also return `access_token` for API clients, who send `Authorization: Bearer <token>`.
Cookie-authenticated writes (POST/PATCH/DELETE) must include the header `X-GreenHire-Client: 1` (CSRF guard). Auth endpoints are rate limited per IP (default 10/min, `429` when exceeded).
If `SUPABASE_JWT_SECRET` is set, Supabase access tokens are accepted too and mapped to a local user.

| Method | Path | Auth | Notes |
|---|---|---|---|
| POST | `/auth/register` | none | `{email, password, full_name?}`. Password ≥10 chars, mixed. `409` if email exists. Emails in `ADMIN_EMAILS` get the admin role |
| POST | `/auth/login` | none | `{email, password}`. Same `401` message for unknown email and wrong password |
| POST | `/auth/logout` | none | Clears the cookie |
| GET | `/auth/me` | user | Current user |
| PATCH | `/me` | user | `{full_name?, ai_processing_consent?}`. Consent changes are timestamped and audited |
| GET | `/me/preferences` | user | Theme, timezone, scoring weights, alert settings |
| PATCH | `/me/preferences` | user | `scoring_weights` must contain all six keys and total 100 (`422` otherwise) |
| DELETE | `/me` | user | `{confirm_email}`. Deletes the user, all owned rows (cascade) and uploaded files |
| PATCH | `/sources/{key}` | admin | `{enabled}`. `409` when the source is unavailable or awaiting credentials |

## Phase 4: CVs and profiles

All endpoints need a signed-in user and only ever return that user's rows (other users' ids give `404`).

| Method | Path | Notes |
|---|---|---|
| POST | `/cvs` | Multipart `file` (PDF, DOCX or TXT, max `MAX_UPLOAD_MB`, default 10) and optional `profile_id`. Checks magic bytes, rejects macro files and zip bombs, stores with 0600 permissions. Parses immediately and returns the CV with `parsed_data`. Max 30 CVs, 20 uploads an hour |
| GET | `/cvs` | List, newest first |
| GET | `/cvs/{id}` | Detail with `parsed_data` and the first 4,000 characters of extracted text |
| POST | `/cvs/{id}/reparse` | Parse again (for example after turning AI consent on) |
| POST | `/cvs/{id}/apply` | `{profile_id?, overwrite}`. No `profile_id` creates a new profile. Without `overwrite`, only empty fields are filled and skills are added. `409` if the CV did not parse |
| DELETE | `/cvs/{id}` | Deletes the row and the file |
| GET / POST | `/profiles` | List, or create `{label, ...}`. Max 10 profiles. The first one becomes the default |
| POST | `/profiles/demo` | Creates the editable demo profile (Abhishek Kumar sample data) |
| GET / PATCH / DELETE | `/profiles/{id}` | `PATCH` takes any profile field, `skills: [{name}]` replaces the skill list, `is_default: true` makes it the default |

Parsing: the rules parser runs on the server. The Claude parser (`ANTHROPIC_MODEL`, default `claude-opus-5-5`) runs only when the user has given AI consent and `ANTHROPIC_API_KEY` is set; any skill Claude returns without supporting text in the CV is dropped. If Claude fails or refuses, the rules parser is used and `parse_method` says so. Skills listed only under interests are reported as `interest_terms` and not counted as skills.

## Phase 5: agents and assistant

| Method | Path | Auth | Notes |
|---|---|---|---|
| GET | `/assistant/status` | user | `{ai_configured, ai_consent}` |
| POST | `/assistant/chat` | user | `{messages: [{role, content}], profile_id?}`, last message from the user, up to 40 turns (the last 12 are used). Returns `{reply, mode, citations, tools_used, warnings, ai_consent, run_id}`. 60 messages an hour |
| GET | `/agents/skill-gaps?profile_id=` | user | Skills requested by open jobs in the profile's sectors that the profile lacks, with example job links. Default profile if no id. `404` without a profile |
| GET | `/agents/job-fit/{job_id}?profile_id=` | user | Matched and missing skills plus a checklist (India eligibility, experience, salary, deadline, verification). `404` for expired or removed jobs |
| GET | `/agents/runs?agent=&limit=&all_users=` | user | Your agent runs. `all_users=true` only works for admins |
| POST | `/agents/specialist/run`, `/agents/remote/run` | admin | Re-tag every stored job. Audited |

How the assistant stays honest:
- **Claude mode** (`ANTHROPIC_API_KEY` set): Claude can only see data through tools (`search_jobs`, `get_job`, `market_overview`, `source_status`, and with AI consent `my_profile`, `skill_gaps`, `job_fit`, `my_applications`). Without consent the profile tools are not offered and are refused if called. Any URL in the reply that no tool returned is replaced with "[link removed: not from GreenHire data]". At most 6 tool rounds per message.
- **Search mode** (no key): keyword intent detection over the same functions. Nothing leaves the server.
- Every chat is logged in `agent_runs` with mode, tools used and token count. Message text is not stored.

Remote agent rules: `india_eligible` is `true` only when the posting says worldwide or names India (or the job is located in India), `false` only when it restricts to places that exclude India, and `null` otherwise (including APAC/Asia restrictions and onsite jobs abroad that offer visa sponsorship). `eligibility_evidence` quotes the sentence it used.

## Phase 6: jobs and discovery

| Method | Path | Auth | Notes |
|---|---|---|---|
| GET | `/jobs` | user | Filters: `q` (Boolean), `category`*, `arrangement`*, `remote_scope`*, `india_eligible`, `country`*, `source`*, `level`*, `employment`*, `posted_within_days`, `salary_disclosed`, `status`*, `sort` (`newest` or `relevance`), `page`, `page_size` (max 100). `*` = repeatable. Returns `{items, total, page, page_size, highlight}`. A bad query returns `422` with a plain explanation |
| GET | `/jobs/facets` | user | Counts by category, arrangement and source, plus totals, for the filter menus |
| GET | `/jobs/{id}` | user | Full job with description, label evidence (`eligibility_evidence`, `category_evidence`), change history and `also_listed_on` (exact duplicates from other sources) |
| POST | `/discovery/run` | admin | `{sources: [], force: false}`. Empty list = every enabled source. Runs in the background (`202`); each source is logged as an `agent_runs` row (`agent=discovery`). Without `force`, a source is skipped if it ran inside its minimum interval (search and career-page sources: once a day). Audited |
| PATCH | `/sources/{key}` | admin | `{enabled}`. Sources that are unavailable or waiting for keys cannot be enabled (`409`). Audited |

**Boolean search.** `AND`, `OR`, `NOT` or a leading `-`, brackets and `"exact phrases"`. Words side by side are joined with AND. Example: `carbon AND (MRV OR "soil carbon") -senior`. It compiles to Postgres full-text search, so plurals and word endings match (`market` finds `markets`).

**What discovery stores.** Only jobs from permitted sources (see the source registry). Jobs from general boards are kept only when the Specialist agent says they are climate roles. Each job keeps its source URL. Re-seeing a job updates it and records a history row; the same posting from two sources is linked, not duplicated. Salaries are stored only when the posting states them (Adzuna's predicted salaries are dropped).

## Phase 7: verification, dedupe and match scores

| Method | Path | Auth | Notes |
|---|---|---|---|
| POST | `/jobs/{id}/verify` | user | Checks now whether the job is still open. Returns the new status and the stored check. 20 an hour |
| GET | `/jobs/{id}/match?profile_id=` | user | Score from 0 to 100 with every part: `components.{technical_skills, experience, education, industry, location, seniority}` each with `score` (or not scored), `weight` and `detail`, plus `coverage`, matching and missing skills, recommendations. Uses your active or default profile and your weights. `404` without a profile |
| GET | `/jobs?sort=match` | user | Best match first. Every item also carries `match_score` once you have a profile. `422` without a profile |
| GET | `/jobs/{id}` | user | Now includes `verifications` (last 5 checks with reason, snippet, HTTP status and warning flags) |
| POST | `/verification/run` | admin | `{limit}` (max 500). Checks jobs not checked in 3 days, oldest first, in the background. Audited |
| POST | `/dedupe/run` | admin | Links listings of the same job on different sources. Audited |

**How a job is verified.** Each check writes a `job_verifications` row, and only a check can change the status.
1. A deadline that has passed means expired; one within 7 days means closing soon.
2. A job its source's API or feed listed in the last 36 hours is verified open, and the evidence names the source. Search results don't count. When an employer's own board stops listing a job, discovery marks it removed.
3. Otherwise GreenHire loads the job page once. It never does this for sites that forbid bots (LinkedIn, Naukri, Indeed, Glassdoor, foundit, Monster and similar), or where robots.txt says no. A 404 or a "job not found" redirect means removed. Text such as "position has been filled" means expired. A page showing the job title means verified open. Anything else, including 403s, timeouts and pages built by JavaScript, leaves the status unchanged and records why.
4. Warning signs are stored and shown: fees or deposits, applying to a personal email, no company name.

**How duplicates are found.** The same normalised URL or identical content, or across two sources the same company (ignoring Inc, GmbH and similar suffixes) with a near-identical title (ignoring tags like m/w/d) and no conflicting country. The oldest listing is kept and the others point to it.

**How the match score works.** Each of the six parts is scored from 0 to 100, using only what the posting and the profile actually say. Parts that can't be judged are left out, and the remaining weights are scaled up to cover the gap. When less than half of the weights can be judged, there's no overall score, only the parts. Weights come from `PATCH /me/preferences` (`scoring_weights`, which must add up to 100). Changing the weights or the profile recomputes stored scores. AI explanations and embeddings are not part of the score.

## Phase 8: companies and recruiters

| Method | Path | Auth | Notes |
|---|---|---|---|
| GET | `/companies?q=&category=&hiring=&watch_list=&page=&page_size=` | user | Organisations with sector tags, open role counts (and how many are open to India), job board, and where they were found |
| GET | `/companies/potential?profile_id=&limit=` | user | Potential Employers for your profile, with reasons and a suggested next step. Hiring organisations come first, then up to half as many with no open roles. `404` without a profile |
| GET | `/companies/{id}` | user | Organisation, its open roles, published recruitment contacts, and `facts`: each researched fact with the page it came from and whether it was checked |
| GET | `/recruiters?q=` | user | Published contacts only, each with `source_url` and `verification` |
| POST | `/companies/sync` | admin | Adds the watch list, links stored jobs to organisations and reads contacts from postings. Audited |
| POST | `/companies/research/run` | admin | `{limit}`. In the background: checks websites, finds careers pages and job boards. Audited |
| POST | `/companies/{id}/research` | admin | Researches one organisation now |

**Where company facts come from.**
- The watch list in `app/integrations/watch_list.py` comes from the brief. It holds names, GreenHire's own sector tags, and starting websites marked "not checked".
- A website counts as checked only when the page loads and shows the organisation's name. The description is the site's own meta description, stored with its URL.
- A careers page or LinkedIn company page is stored only when the organisation's own website links to it.
- A job board (Greenhouse, Lever or Ashby) is stored when the organisation's pages link to it and its public API answers. For Greenhouse, it is also stored when the API returns a board carrying the same name. Found boards are added to employer-board discovery automatically. Watch-list employers keep every role, and other employers keep only climate roles.
- Robots.txt is respected. Sites that forbid bots are never loaded.

**Recruiter rules.**
- A contact is listed only when an employer published it, for now an email in a stored job posting.
- A name is kept only when it is written right next to the email. Otherwise the contact is shown as the organisation's recruitment inbox.
- Personal mailboxes are skipped. A LinkedIn profile is kept only when the same posting links it next to the contact.
- GreenHire never contacts anyone.

## Phase 9: application tracker and toolkit

| Method | Path | Auth | Notes |
|---|---|---|---|
| GET | `/applications` | user | The Kanban board: ten stage columns with cards in order, `total`, and `follow_ups_due` |
| POST | `/applications` | user | `{job_id}` tracks a GreenHire job (returns the existing card with `200` if it is already tracked), or `{job_title, company_name, job_url?}` for a role found elsewhere. Optional `stage`, `profile_id`, `notes` |
| GET | `/applications/by-job/{job_id}` | user | `{application}` or `null`, for the job page |
| GET | `/applications/{id}` | user | Card with notes, recruiter fields, interview feedback, history (`events`), drafts (`documents`) and `published_contacts` the employer published for that organisation |
| PATCH | `/applications/{id}` | user | Any of `job_title, company_name, job_url, notes, recruiter_name, recruiter_email, recruiter_linkedin, interview_feedback, outcome, follow_up_at, applied_at`. Follow-up changes are logged |
| POST | `/applications/{id}/move` | user | `{stage, position?}`. Moves the card and renumbers the column; returns the board. Moving to Applied sets `applied_at` and a follow-up 7 days later if none is set. Moving to Offer, Rejected or Withdrawn clears a pending follow-up |
| POST | `/applications/{id}/notes` | user | `{text}`. Adds a note to the history |
| DELETE | `/applications/{id}` | user | Deletes the card, its history and its drafts. Audited |
| GET | `/toolkit/cv-analysis?profile_id=&cv_id=` | user | Checks on the profile (summary, dates, action verbs, figures, evidence, studies in progress) and, when a parsed CV file is linked, on its text (headings, email, phone, length) |
| GET | `/toolkit/ats-check?job_id=&profile_id=&cv_id=` | user | Each keyword GreenHire recognises in the posting, and whether the profile and CV file contain it. `coverage` is plain overlap, not a pass mark |
| GET | `/toolkit/roadmap?profile_id=` | user | A 90-day plan from the skill gaps measured in stored jobs, with example postings. No course names are recommended |
| POST | `/toolkit/drafts` | user | `{kind, job_id or application_id, profile_id?, use_ai?}`. `kind` is `tailored_cv`, `cover_letter`, `recruiter_email`, `linkedin_note` or `interview_prep`. Stores and returns the draft with `meta` (warnings, placeholders, matched and missing skills). 60 an hour |
| GET | `/documents?application_id=&job_id=&kind=` | user | Your drafts, newest first |
| GET / PATCH / DELETE | `/documents/{id}` | user | Read, edit (`{title, content}`; marks it edited) or delete a draft |
| GET | `/documents/{id}/export?format=docx\|pdf\|txt` | user | Download |

**Draft rules.**
- Every sentence about the candidate comes from a profile field. No skill, number, employer, date or degree is added. An MBA in progress stays "in progress".
- Skills the posting asks for that the profile lacks are listed in `meta.missing_skills` and left out of the text.
- Anything missing (email, phone, dates, why this organisation) is a visible `[placeholder]`.
- Claude polish (cover letter, recruiter email, LinkedIn note) runs only with `use_ai`, an API key and the user's AI-processing consent. Only the profile facts and the posting are sent. A Claude draft with a figure that is not in the profile or posting is discarded and the rules draft is kept; skills it mentions that the profile does not show are flagged.
- GreenHire never sends a draft. The user copies or downloads it.

## Phase 10: scheduling and notifications

| Method | Path | Auth | Notes |
|---|---|---|---|
| GET | `/notifications?unread=&page=&page_size=` | user | In-app notifications, newest first, with `unread` and `email: {configured, last}` (status of the last email attempt, never a secret) |
| GET | `/notifications/unread-count` | user | For the badge in the sidebar |
| POST | `/notifications/{id}/read`, `/notifications/read-all` | user | Mark read |
| DELETE | `/notifications/{id}` | user | |
| GET | `/schedules` | user | Your scheduled runs with next run, last status and the last run's summary, plus your time zone |
| POST | `/schedules` | user | `{name, frequency: every_3h\|every_6h\|every_12h\|daily\|weekly, run_hour_local?, run_weekday?, categories?, queries?, source_keys?, steps?, enabled?}`. Up to 5 per user |
| PATCH / DELETE | `/schedules/{id}` | user | Changing timing or turning it on recomputes `next_run_at` |
| POST | `/schedules/{id}/run` | user | Runs it now in the background. 6 an hour |
| GET / POST | `/saved-searches` | user | `{name, query, filters, alerts_enabled}`. `query` uses the Boolean syntax; `filters` keeps `category, arrangement, india_eligible, source, posted_within_days, salary_disclosed`. Up to 20 |
| GET / PATCH / DELETE | `/saved-searches/{id}` | user | Turning alerts on counts only jobs found from then on |
| POST | `/alerts/run` | admin | Runs the hourly alerts now. Audited |

**What a scheduled run does.** Discover (every enabled source, or the ones named) → link duplicates → verify up to 50 jobs that are due → score new jobs against your active profile → one notification listing the jobs at or above your alert threshold. Sources keep their own minimum interval and daily quota, so a schedule never forces a source; one that ran recently is skipped and shown as skipped. `categories` and `queries` only narrow what you are told about. Every run is an `agent_runs` row linked to the schedule; a failed run is recorded, you are notified, and it tries again at the next time.

**Alerts (hourly).** Follow-up due on a card that is not closed; a tracked job you have not applied to closes within 3 days (deadline from the posting); a saved search with alerts has jobs found since the last alert. Each alert is sent once (`dedupe_key`).

**Email.** Sent only to the account's own address, only when the user leaves email alerts on, and only when Resend or SMTP is configured. Every attempt is stored with its delivery status and error.

## Phase 11: admin and monitoring

Every route needs the admin role (403 otherwise) and every change is written to `audit_logs` with the admin's id and IP.

| Method | Path | Notes |
|---|---|---|
| GET | `/admin/overview` | Users, jobs by status, duplicates, sources on and failing, agent runs in 24 hours by status, server errors and failed emails in 7 days |
| GET | `/admin/health` | Database size, version, pgvector, connections, migration; row counts and sizes for the main tables; Redis memory; the last alerts, scheduler, discovery and verification runs |
| GET | `/admin/users?q=&page=&size=` | Search by email or name. No password hashes |
| PATCH | `/admin/users/{id}` | `{role?: user\|admin, is_active?}`. You cannot change yourself; the last active admin cannot be demoted. Disabling signs the person out at once |
| GET | `/admin/integrations` | Each provider: env var names (never values), configured, enabled, status, last check, usage this period and limit, provider-reported numbers, the sources that use it, and for Anthropic the model |
| PATCH | `/admin/integrations/{key}` | `{enabled?, quota_limit?, clear_quota?, quota_period?: day\|month, model?}` (`model` only for `anthropic`, from an allowlist) |
| POST | `/admin/integrations/{key}/check` | One cheap real call: Anthropic model lookup, SerpAPI account (searches left), SMTP connect and sign-in without sending. 409 if not configured or the provider has no free check. 20 an hour |
| POST | `/admin/integrations/email/test` | Sends one email to the signed-in admin only. 5 an hour |
| GET | `/admin/runs?agent=&status=&days=&page=&size=` | Agent runs with the user's email and counts by agent and status |
| GET | `/admin/runs/{id}` | Adds `input` and `output_summary` |
| GET | `/admin/duplicates?page=&size=` | Each hidden duplicate with the original shown in its place |
| POST | `/admin/duplicates/{job_id}/unlink` | Shows the job again and marks it so dedupe does not relink it; recorded in `job_history` |
| POST | `/admin/jobs/reprocess` | `{steps: [classify, eligibility, dedupe, verify]}` → 202, runs in the background; each step is an agent run. 6 an hour |
| GET | `/admin/errors?kind=server\|agent\|source\|email&days=` | One feed of unhandled server errors (with traceback), failed agent runs, failing sources and emails that were not sent |
| GET | `/admin/audit?action=&page=&size=` | The audit log, filterable by action prefix (for example `admin.`) |

**Switches and limits.** A provider that is turned off, or that reached its limit, is not called: discovery skips its sources with the reason, email alerts stay in the app, and Claude features fall back to their no-AI mode. Usage is counted from GreenHire's own records (requests logged by discovery runs, tokens recorded by agent runs, emails attempted), so it only covers this app's calls. SerpAPI's own numbers, shown after a check, cover every app that uses the key.

**Errors.** An unhandled exception returns `500 {"detail": "Something went wrong on our side. It has been logged."}` and is stored in `error_logs`. Request bodies are never stored.

