# Database schema

PostgreSQL 16 with the `vector` extension. Generated from the SQLAlchemy models in `backend/app/models`.
Migrations live in `backend/alembic/versions` (`uv run alembic upgrade head`).

All primary keys are UUIDs. `created_at` / `updated_at` are set by the database.

## agent_runs

| Column | Type | Null | Notes |
|---|---|---|---|
| id | UUID | no | PK |
| agent | VARCHAR(60) | no | indexed |
| trigger | VARCHAR(30) | no |  |
| user_id | UUID | yes | FK → users.id (SET NULL), indexed |
| scheduled_task_id | UUID | yes | FK → scheduled_tasks.id (SET NULL) |
| status | VARCHAR(20) | no | indexed |
| started_at | DATETIME | no |  |
| finished_at | DATETIME | yes |  |
| input | JSONB | no |  |
| output_summary | JSONB | no |  |
| items_processed | INTEGER | no |  |
| tokens_used | INTEGER | no |  |
| error | TEXT | yes |  |
| warnings | ARRAY | no |  |

## api_integrations

| Column | Type | Null | Notes |
|---|---|---|---|
| id | UUID | no | PK |
| key | VARCHAR(60) | no | unique |
| name | VARCHAR(120) | no |  |
| category | VARCHAR(30) | no |  |
| enabled | BOOLEAN | no |  |
| configured | BOOLEAN | no |  |
| status | VARCHAR(30) | no |  |
| config | JSONB | no |  |
| encrypted_secret | TEXT | yes |  |
| quota_limit | INTEGER | yes |  |
| quota_used | INTEGER | no |  |
| quota_period | VARCHAR(20) | yes |  |
| quota_reset_at | DATETIME | yes |  |
| last_checked_at | DATETIME | yes |  |
| last_error | TEXT | yes |  |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

## application_documents

| Column | Type | Null | Notes |
|---|---|---|---|
| id | UUID | no | PK |
| application_id | UUID | yes | FK → applications.id (CASCADE), indexed |
| user_id | UUID | no | FK → users.id (CASCADE), indexed |
| job_id | UUID | yes | FK → jobs.id (SET NULL) |
| kind | VARCHAR(40) | no |  |
| title | VARCHAR(300) | no |  |
| content | TEXT | yes |  |
| storage_path | VARCHAR(500) | yes |  |
| generated_by | VARCHAR(40) | yes | template or claude |
| profile_id | UUID | yes | FK → candidate_profiles.id (SET NULL) |
| meta | JSONB | no | Warnings, placeholders, matched and missing skills, edited flag |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

## application_events

| Column | Type | Null | Notes |
|---|---|---|---|
| id | UUID | no | PK |
| application_id | UUID | no | FK → applications.id (CASCADE), indexed |
| event_type | VARCHAR(40) | no |  |
| from_stage | VARCHAR(40) | yes |  |
| to_stage | VARCHAR(40) | yes |  |
| note | TEXT | yes |  |
| created_at | DATETIME | no |  |

## applications

| Column | Type | Null | Notes |
|---|---|---|---|
| id | UUID | no | PK |
| user_id | UUID | no | FK → users.id (CASCADE), indexed |
| job_id | UUID | yes | FK → jobs.id (SET NULL), indexed |
| profile_id | UUID | yes | FK → candidate_profiles.id (SET NULL) |
| job_title | VARCHAR(400) | no |  |
| company_name | VARCHAR(300) | no |  |
| job_url | VARCHAR(1500) | yes |  |
| stage | VARCHAR(19) | no | indexed |
| board_position | INTEGER | no |  |
| applied_at | DATETIME | yes |  |
| follow_up_at | DATETIME | yes |  |
| notes | TEXT | yes |  |
| recruiter_name | VARCHAR(200) | yes |  |
| recruiter_email | VARCHAR(320) | yes |  |
| recruiter_linkedin | VARCHAR(500) | yes |  |
| interview_feedback | TEXT | yes |  |
| outcome | VARCHAR(60) | yes |  |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

## audit_logs

| Column | Type | Null | Notes |
|---|---|---|---|
| id | UUID | no | PK |
| user_id | UUID | yes | FK → users.id (SET NULL), indexed |
| action | VARCHAR(80) | no | indexed |
| entity_type | VARCHAR(60) | yes |  |
| entity_id | VARCHAR(64) | yes |  |
| ip_address | VARCHAR(64) | yes |  |
| details | JSONB | no |  |
| created_at | DATETIME | no | indexed |

## candidate_profiles

| Column | Type | Null | Notes |
|---|---|---|---|
| id | UUID | no | PK |
| user_id | UUID | no | FK → users.id (CASCADE), indexed |
| label | VARCHAR(120) | no |  |
| full_name | VARCHAR(200) | yes |  |
| headline | VARCHAR(300) | yes |  |
| summary | TEXT | yes |  |
| location | VARCHAR(200) | yes |  |
| country_code | VARCHAR(2) | yes |  |
| years_experience | DOUBLE | yes |  |
| education | JSONB | no |  |
| experience | JSONB | no |  |
| certifications | JSONB | no |  |
| projects | JSONB | no |  |
| tools | ARRAY | no |  |
| achievements | ARRAY | no |  |
| interests | ARRAY | no |  |
| target_roles | ARRAY | no |  |
| work_preferences | JSONB | no |  |
| is_default | BOOLEAN | no |  |
| is_demo | BOOLEAN | no |  |
| embedding | VECTOR(384) | yes |  |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

## companies

| Column | Type | Null | Notes |
|---|---|---|---|
| id | UUID | no | PK |
| name | VARCHAR(300) | no |  |
| normalized_name | VARCHAR(300) | no | unique, indexed |
| org_type | VARCHAR(40) | yes |  |
| country | VARCHAR(100) | yes |  |
| sector | VARCHAR(120) | yes |  |
| website | VARCHAR(500) | yes |  |
| domain | VARCHAR(255) | yes | indexed |
| careers_url | VARCHAR(800) | yes |  |
| linkedin_url | VARCHAR(500) | yes |  |
| logo_url | VARCHAR(800) | yes |  |
| description | TEXT | yes |  |
| activities | ARRAY | no |  |
| portfolio_evidence | JSONB | no |  |
| ats_type | VARCHAR(20) | yes |  |
| ats_slug | VARCHAR(120) | yes |  |
| is_seed | BOOLEAN | no |  |
| discovered_via | VARCHAR(60) | yes |  |
| last_researched_at | DATETIME | yes |  |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

## contacts

| Column | Type | Null | Notes |
|---|---|---|---|
| id | UUID | no | PK |
| user_id | UUID | no | FK → users.id (CASCADE), indexed |
| recruiter_id | UUID | yes | FK → recruiters.id (SET NULL) |
| name | VARCHAR(200) | no |  |
| company_name | VARCHAR(300) | yes |  |
| email | VARCHAR(320) | yes |  |
| linkedin_url | VARCHAR(500) | yes |  |
| status | VARCHAR(30) | no |  |
| last_contacted_at | DATETIME | yes |  |
| notes | TEXT | yes |  |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

## cv_documents

| Column | Type | Null | Notes |
|---|---|---|---|
| id | UUID | no | PK |
| user_id | UUID | no | FK → users.id (CASCADE), indexed |
| profile_id | UUID | yes | FK → candidate_profiles.id (SET NULL), indexed |
| original_filename | VARCHAR(255) | no |  |
| mime_type | VARCHAR(120) | no |  |
| size_bytes | BIGINT | no |  |
| sha256 | VARCHAR(64) | no | indexed |
| storage_path | VARCHAR(500) | no | disk path, or `db:...` when the file is in file_data |
| file_data | BYTEA | yes | the CV file on serverless hosting (CV_STORAGE=database); loaded only when read |
| parse_status | VARCHAR(7) | no |  |
| parse_method | VARCHAR(30) | yes |  |
| parsed_text | TEXT | yes |  |
| parsed_data | JSONB | no |  |
| parse_error | TEXT | yes |  |
| parsed_at | DATETIME | yes |  |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

## job_history

| Column | Type | Null | Notes |
|---|---|---|---|
| id | UUID | no | PK |
| job_id | UUID | no | FK → jobs.id (CASCADE), indexed |
| changed_at | DATETIME | no |  |
| change_type | VARCHAR(40) | no |  |
| changes | JSONB | no |  |

## job_matches

| Column | Type | Null | Notes |
|---|---|---|---|
| id | UUID | no | PK |
| job_id | UUID | no | FK → jobs.id (CASCADE), indexed |
| profile_id | UUID | no | FK → candidate_profiles.id (CASCADE), indexed |
| overall_score | FLOAT | no |  |
| component_scores | JSONB | no |  |
| weights_used | JSONB | no |  |
| matching_skills | ARRAY | no |  |
| missing_skills | ARRAY | no |  |
| experience_gaps | ARRAY | no |  |
| education_fit | TEXT | yes |  |
| location_fit | TEXT | yes |  |
| relevance_explanation | TEXT | yes |  |
| recommendations | ARRAY | no |  |
| method | VARCHAR(20) | no |  |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

Composite unique: uq_job_matches_job_id

Extra indexes: ix_job_matches_score

## job_reports

| Column | Type | Null | Notes |
|---|---|---|---|
| id | UUID | no | PK |
| job_id | UUID | no | FK → jobs.id (CASCADE), indexed |
| user_id | UUID | no | FK → users.id (CASCADE) |
| reason | VARCHAR(60) | no |  |
| details | TEXT | yes |  |
| status | VARCHAR(20) | no |  |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

## job_sources

| Column | Type | Null | Notes |
|---|---|---|---|
| id | UUID | no | PK |
| key | VARCHAR(60) | no | unique |
| name | VARCHAR(120) | no |  |
| kind | VARCHAR(11) | no |  |
| region | VARCHAR(30) | no |  |
| homepage_url | VARCHAR(500) | yes |  |
| status | VARCHAR(20) | no |  |
| status_reason | TEXT | yes |  |
| enabled | BOOLEAN | no |  |
| requires_credentials | BOOLEAN | no |  |
| credential_env_vars | ARRAY | no |  |
| access_method | TEXT | yes |  |
| terms_notes | TEXT | yes |  |
| rate_limit_per_minute | INTEGER | no |  |
| config | JSONB | no |  |
| last_run_at | DATETIME | yes |  |
| last_success_at | DATETIME | yes |  |
| last_error | TEXT | yes |  |
| last_error_at | DATETIME | yes |  |
| consecutive_failures | INTEGER | no |  |
| jobs_found_total | INTEGER | no |  |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

## job_verifications

| Column | Type | Null | Notes |
|---|---|---|---|
| id | UUID | no | PK |
| job_id | UUID | no | FK → jobs.id (CASCADE), indexed |
| checked_at | DATETIME | no |  |
| method | VARCHAR(40) | no |  |
| http_status | INTEGER | yes |  |
| final_url | VARCHAR(1500) | yes |  |
| apply_link_ok | BOOLEAN | yes |  |
| result_status | VARCHAR(21) | no |  |
| evidence | JSONB | no |  |
| suspicious_flags | ARRAY | no |  |
| error | TEXT | yes |  |

## jobs

| Column | Type | Null | Notes |
|---|---|---|---|
| id | UUID | no | PK |
| source_id | UUID | no | FK → job_sources.id (RESTRICT), indexed |
| company_id | UUID | yes | FK → companies.id (SET NULL), indexed |
| external_id | VARCHAR(255) | no |  |
| title | VARCHAR(400) | no |  |
| normalized_title | VARCHAR(400) | no | indexed |
| company_name | VARCHAR(300) | no |  |
| company_logo_url | VARCHAR(800) | yes |  |
| location_raw | VARCHAR(500) | yes |  |
| country_codes | ARRAY | no |  |
| work_arrangement | VARCHAR(11) | no |  |
| remote_scope | VARCHAR(18) | no |  |
| eligible_countries | ARRAY | no |  |
| eligible_regions | ARRAY | no |  |
| india_eligible | BOOLEAN | yes |  |
| eligibility_evidence | TEXT | yes |  |
| employment_type | VARCHAR(11) | no |  |
| experience_level | VARCHAR(7) | no |  |
| experience_min_years | FLOAT | yes |  |
| salary_min | NUMERIC(14, 2) | yes |  |
| salary_max | NUMERIC(14, 2) | yes |  |
| salary_currency | VARCHAR(3) | yes |  |
| salary_period | VARCHAR(7) | no |  |
| salary_source | VARCHAR(13) | no |  |
| visa_sponsorship | BOOLEAN | yes |  |
| english_language | BOOLEAN | yes |  |
| description | TEXT | yes |  |
| responsibilities | ARRAY | no |  |
| qualifications | ARRAY | no |  |
| skills | ARRAY | no |  |
| education_requirement | TEXT | yes |  |
| categories | ARRAY | no |  |
| industry | VARCHAR(120) | yes |  |
| relevance_score | FLOAT | yes |  |
| source_url | VARCHAR(1500) | no |  |
| apply_url | VARCHAR(1500) | yes |  |
| normalized_url | VARCHAR(1500) | no | indexed |
| content_hash | VARCHAR(64) | no | indexed |
| posted_at | DATETIME | yes |  |
| deadline_at | DATETIME | yes |  |
| discovered_at | DATETIME | no |  |
| last_checked_at | DATETIME | yes |  |
| verification_status | VARCHAR(21) | no |  |
| extraction_confidence | FLOAT | no |  |
| duplicate_of_id | UUID | yes | FK → jobs.id (SET NULL), indexed |
| is_fixture | BOOLEAN | no |  |
| dedupe_exempt | BOOLEAN | no | An admin said this is not a duplicate; automatic dedupe leaves it alone |
| raw | JSONB | no |  |
| embedding | VECTOR(384) | yes |  |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

Composite unique: uq_jobs_source_external

Extra indexes: ix_jobs_categories, ix_jobs_status_arr, ix_jobs_countries, ix_jobs_fts, ix_jobs_posted_at

## notifications

| Column | Type | Null | Notes |
|---|---|---|---|
| id | UUID | no | PK |
| user_id | UUID | no | FK → users.id (CASCADE), indexed |
| type | VARCHAR(40) | no |  |
| title | VARCHAR(300) | no |  |
| body | TEXT | yes |  |
| link | VARCHAR(500) | yes |  |
| channel | VARCHAR(6) | no |  |
| delivery_status | VARCHAR(20) | no |  |
| delivery_error | TEXT | yes |  |
| read_at | DATETIME | yes |  |
| dedupe_key | VARCHAR(200) | yes | indexed. Stops the same reminder being sent twice |
| created_at | DATETIME | no | indexed |

## profile_skills

| Column | Type | Null | Notes |
|---|---|---|---|
| id | UUID | no | PK |
| profile_id | UUID | no | FK → candidate_profiles.id (CASCADE), indexed |
| skill_id | UUID | no | FK → skills.id (CASCADE) |
| source | VARCHAR(20) | no |  |
| evidence | TEXT | yes |  |

Composite unique: uq_profile_skills_profile_id

## recruiters

| Column | Type | Null | Notes |
|---|---|---|---|
| id | UUID | no | PK |
| company_id | UUID | no | FK → companies.id (CASCADE), indexed |
| name | VARCHAR(200) | no |  |
| designation | VARCHAR(200) | yes |  |
| work_email | VARCHAR(320) | yes |  |
| linkedin_url | VARCHAR(500) | yes |  |
| source_url | VARCHAR(1000) | no |  |
| verification | VARCHAR(15) | no |  |
| last_seen_at | DATETIME | yes |  |
| notes | TEXT | yes |  |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

## saved_jobs

| Column | Type | Null | Notes |
|---|---|---|---|
| id | UUID | no | PK |
| user_id | UUID | no | FK → users.id (CASCADE), indexed |
| job_id | UUID | no | FK → jobs.id (CASCADE) |
| created_at | DATETIME | no |  |

Composite unique: uq_saved_jobs_user_id

## saved_searches

| Column | Type | Null | Notes |
|---|---|---|---|
| id | UUID | no | PK |
| user_id | UUID | no | FK → users.id (CASCADE), indexed |
| name | VARCHAR(150) | no |  |
| query | TEXT | yes |  |
| filters | JSONB | no |  |
| alerts_enabled | BOOLEAN | no |  |
| last_alerted_at | DATETIME | yes |  |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

## scheduled_tasks

| Column | Type | Null | Notes |
|---|---|---|---|
| id | UUID | no | PK |
| user_id | UUID | no | FK → users.id (CASCADE), indexed |
| name | VARCHAR(150) | no |  |
| frequency | VARCHAR(9) | no |  |
| run_hour_local | INTEGER | yes |  |
| run_weekday | INTEGER | yes |  |
| categories | ARRAY | no |  |
| queries | ARRAY | no |  |
| source_keys | ARRAY | no |  |
| steps | JSONB | no |  |
| enabled | BOOLEAN | no |  |
| next_run_at | DATETIME | yes | indexed |
| last_run_at | DATETIME | yes |  |
| last_status | VARCHAR(20) | yes |  |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

## search_history

| Column | Type | Null | Notes |
|---|---|---|---|
| id | UUID | no | PK |
| user_id | UUID | no | FK → users.id (CASCADE), indexed |
| query | TEXT | yes |  |
| filters | JSONB | no |  |
| result_count | INTEGER | no |  |
| created_at | DATETIME | no |  |

## skills

| Column | Type | Null | Notes |
|---|---|---|---|
| id | UUID | no | PK |
| name | VARCHAR(120) | no |  |
| normalized_name | VARCHAR(120) | no | unique, indexed |
| category | VARCHAR(60) | yes |  |
| aliases | ARRAY | no |  |

## user_preferences

| Column | Type | Null | Notes |
|---|---|---|---|
| id | UUID | no | PK |
| user_id | UUID | no | FK → users.id (CASCADE), unique |
| theme | VARCHAR(10) | no |  |
| timezone | VARCHAR(64) | no |  |
| scoring_weights | JSONB | no |  |
| notify_email | BOOLEAN | no |  |
| notify_in_app | BOOLEAN | no |  |
| min_match_for_alert | INTEGER | no |  |
| default_filters | JSONB | no |  |
| active_profile_id | UUID | yes | FK → candidate_profiles.id (SET NULL) |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

## users

| Column | Type | Null | Notes |
|---|---|---|---|
| id | UUID | no | PK |
| email | VARCHAR(320) | no | unique, indexed |
| password_hash | VARCHAR(255) | yes |  |
| full_name | VARCHAR(200) | yes |  |
| role | VARCHAR(5) | no |  |
| is_active | BOOLEAN | no |  |
| auth_provider | VARCHAR(30) | no |  |
| external_auth_id | VARCHAR(255) | yes | unique |
| ai_processing_consent | BOOLEAN | no |  |
| ai_consent_at | DATETIME | yes |  |
| last_login_at | DATETIME | yes |  |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

## Deduplication

1. `normalized_url` (scheme, `www.`, tracking params and trailing slashes stripped).
2. `(source_id, external_id)` unique per source.
3. `content_hash` of normalised title + company + location.
4. Fuzzy match (rapidfuzz) on title and company within 30 days; the newer row gets `duplicate_of_id`.

## error_logs

Unhandled server errors, for the admin error log. Request bodies are never stored.

| Column | Type | Null | Notes |
|---|---|---|---|
| id | UUID | no | PK |
| method | VARCHAR(10) | no |  |
| path | VARCHAR(500) | no |  |
| error_type | VARCHAR(120) | no |  |
| message | TEXT | no | Up to 2,000 characters |
| traceback | TEXT | yes | Last 6,000 characters |
| user_id | UUID | yes | FK → users.id (SET NULL) |
| created_at | DATETIME | no | indexed |

`api_integrations` holds the admin switches for each external provider: `enabled`, `quota_limit` and `quota_period` (day or month), and in `config` the chosen Claude model and the last numbers the provider reported (for SerpAPI, searches left). It never holds a key; keys come from environment variables.

## History

Changes to a job's title, description, deadline or verification status are written to `job_history` as `{field: [old, new]}`.
