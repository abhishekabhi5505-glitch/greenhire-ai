export type SourceStatus = "fully_integrated" | "partially_integrated" | "awaiting_credentials" | "unavailable" | "temporarily_failing";

export interface Source {
  key: string; name: string; kind: string; region: string; status: SourceStatus; status_reason: string | null;
  enabled: boolean; access_method: string | null; credential_env_vars: string[]; homepage_url: string | null;
  last_success_at: string | null; last_error: string | null; jobs_found_total: number;
  terms_notes: string | null; last_run_at: string | null;
}

export interface Health {
  status: "ok" | "degraded"; environment: string;
  checks: Record<string, { ok: boolean; [k: string]: unknown }>;
  integrations_configured: Record<string, boolean>;
}

export interface User {
  id: string; email: string; full_name: string | null; role: "user" | "admin"; auth_provider: string;
  ai_processing_consent: boolean; ai_consent_at: string | null; created_at: string;
}

export type WeightKey = "technical_skills" | "experience" | "education" | "industry" | "location" | "seniority";
export interface Preferences {
  theme: string; timezone: string; scoring_weights: Record<WeightKey, number>; notify_email: boolean; notify_in_app: boolean;
  min_match_for_alert: number; default_filters: Record<string, unknown>; active_profile_id: string | null;
}

export interface OverviewStats {
  jobs: { total: number; new_today: number; new_this_week: number; verified_open: number; remote: number; hybrid: number; onsite: number; high_match: number };
  me: { saved_jobs: number; applications_submitted: number; interviews: number; rejections: number; offers: number };
  high_match_threshold: number;
  generated_at: string;
}
export interface BreakdownRow { key: string; count: number }

export interface EducationItem { degree: string; institution?: string | null; status?: "completed" | "in_progress" | null; year?: string | null }
export interface ExperienceItem { title?: string | null; organization?: string | null; project?: string | null; location?: string | null; start?: string | null; end?: string | null; current?: boolean; highlights: string[] }
export interface NamedItem { name: string; issuer?: string | null; year?: string | null }
export interface ProfileSkill { name: string; category: string | null; source: string; evidence: string | null }
export interface Profile {
  id: string; label: string; full_name: string | null; headline: string | null; summary: string | null; location: string | null;
  country_code: string | null; years_experience: number | null; education: EducationItem[]; experience: ExperienceItem[];
  certifications: NamedItem[]; projects: NamedItem[]; tools: string[]; achievements: string[]; interests: string[];
  target_roles: string[]; work_preferences: Record<string, unknown>; is_default: boolean; is_demo: boolean; skills: ProfileSkill[];
  created_at: string; updated_at: string;
}
export interface CV {
  id: string; profile_id: string | null; original_filename: string; mime_type: string; size_bytes: number;
  parse_status: "pending" | "parsed" | "failed"; parse_method: "rules" | "claude" | null; parse_error: string | null;
  parsed_at: string | null; created_at: string;
}
export interface CVDetail extends CV {
  parsed_data: {
    full_name?: string | null; years_experience?: number | null; skills?: { name: string; category: string; evidence: string }[];
    experience?: ExperienceItem[]; education?: EducationItem[]; tools?: string[]; interests?: string[]; interest_terms?: string[];
    certifications?: NamedItem[]; warnings?: string[];
  };
  text_preview: string | null;
}

export interface ChatCitation { job_id: string; title: string; company: string; url: string }
export interface ChatReply {
  reply: string; mode: "claude" | "rules"; citations: ChatCitation[]; tools_used: string[]; warnings: string[];
  ai_consent: boolean; run_id: string;
}
export interface SkillGapRow { skill: string; jobs: number; share: number; examples: { id: string; title: string; company: string; url: string }[] }
export interface SkillGaps {
  profile_id: string; jobs_considered: number; sectors: string[]; gaps: SkillGapRow[]; strengths: SkillGapRow[];
  role_search_suggestions: string[]; note: string;
}

export interface JobSourceRef { key: string; name: string; homepage_url: string | null; kind: string; follow_link: boolean }
export interface JobItem {
  id: string; title: string; company: string; url: string; source_url: string; location: string;
  work_arrangement: string; remote_scope: string; india_eligible: "yes" | "no" | "unclear"; eligibility_evidence: string | null;
  categories: string[]; skills: string[]; experience_level: string; salary: string; posted_at: string; deadline: string;
  verification_status: string; source: JobSourceRef | null; description_excerpt?: string | null; discovered_at?: string;
  match_score?: number | null;
}
export interface JobsPage {
  items: JobItem[]; total: number; page: number; page_size: number; highlight: string[];
  match_profile: { id: string; label: string } | null;
}
export interface Verification {
  checked_at: string; method: string; result_status: string; http_status: number | null; reason: string | null;
  snippet: string | null; deadline: string | null; suspicious_flags: string[]; error: string | null;
}
export interface MatchPart { score: number | null; detail: string; assessed: boolean; weight: number; label: string }
export interface JobMatch {
  overall_score: number | null; coverage: number; components: Record<string, MatchPart>; matching_skills: string[];
  missing_skills: string[]; gaps: string[]; recommendations: string[]; explanation: string | null;
  profile: { id: string; label: string };
}
export interface JobFacets {
  total: number; india_eligible: number; categories: { key: string; count: number }[];
  arrangements: { key: string; count: number }[]; sources: { key: string; name: string; count: number }[];
}
export interface JobDetail extends JobItem {
  description: string | null; terms_notes: string | null; employment_type: string; experience_min_years: number | null;
  eligible_countries: string[]; eligible_regions: string[]; country_codes: string[]; relevance_score: number | null;
  category_evidence: Record<string, string[]>; last_checked_at: string | null; company_logo_url: string | null;
  history: { changed_at: string; type: string; fields: string[] }[]; also_listed_on: { source: string; url: string }[];
  verifications: Verification[];
}
export interface JobFit {
  matched_skills: string[]; missing_skills: string[]; note: string;
  checklist: { status: "ok" | "warn" | "info"; item: string; detail: string }[];
}

export interface CompanyItem {
  id: string; name: string; org_type: string | null; country: string; categories: string[];
  website: string | null; website_verified: boolean; careers_url: string | null; linkedin_url: string | null;
  ats: { type: string; slug: string } | null; open_jobs: number; india_eligible_jobs: number;
  is_watch_list: boolean; discovered_via: string | null; last_researched_at: string | null;
}
export interface PotentialEmployer extends CompanyItem {
  rank: number; reasons: string[]; suggested_action: string; best_job: { id: string; title: string; score: number } | null;
}
export interface RecruiterItem {
  id: string; name: string; designation: string | null; work_email: string | null; linkedin_url: string | null;
  source_url: string; verification: "verified_public" | "unverified"; last_seen_at: string | null; notes: string | null;
  company: { id: string; name: string } | null;
}
export interface CompanyDetail extends CompanyItem {
  description: string | null; facts: { field: string; value: string; source: string | null; verified: boolean }[];
  research_errors: string[]; jobs: JobItem[]; recruiters: RecruiterItem[];
}

export type Stage = "interested" | "saved" | "applied" | "recruiter_contacted" | "assessment" | "interview_scheduled"
  | "interview_completed" | "offer_received" | "rejected" | "withdrawn";
export interface AppCard {
  id: string; job_id: string | null; job_title: string; company_name: string; job_url: string | null; stage: Stage;
  stage_label: string; position: number; applied_at: string | null; follow_up_at: string | null; follow_up_due: boolean;
  job_status: string | null; deadline: string | null; updated_at: string;
}
export interface Board {
  columns: { stage: Stage; label: string; closed: boolean; cards: AppCard[] }[]; total: number; follow_ups_due: number;
}
export interface AppEvent { id: string; type: string; from_stage: string | null; to_stage: string | null; note: string | null; created_at: string }
export interface DocSummary {
  id: string; kind: DraftKind; kind_label?: string; title: string; generated_by: string | null; created_at: string;
  updated_at: string; edited?: boolean; application_id?: string | null; job_id?: string | null; meta?: DocMeta;
}
export interface AppDetail extends AppCard {
  notes: string | null; recruiter_name: string | null; recruiter_email: string | null; recruiter_linkedin: string | null;
  interview_feedback: string | null; outcome: string | null; profile_id: string | null; created_at: string;
  company_id: string | null; events: AppEvent[]; documents: DocSummary[];
  published_contacts: { id: string; name: string; designation: string | null; work_email: string | null;
    linkedin_url: string | null; source_url: string; verification: string }[];
  stages: { value: Stage; label: string }[];
}
export type DraftKind = "tailored_cv" | "cover_letter" | "recruiter_email" | "linkedin_note" | "interview_prep";
export interface DocMeta {
  warnings?: string[]; placeholders?: string[]; missing_skills?: string[]; matched_skills?: string[]; notes?: string[];
  never_sent?: string; edited?: boolean; characters?: number; limit?: number;
}
export interface DocFull extends DocSummary { content: string; meta: DocMeta; profile_id: string | null }
export interface Check { status: "ok" | "warn" | "info"; item: string; detail: string }
export interface CVAnalysis { profile_id: string; cv_id: string | null; checks: Check[]; passed: number; total: number; note: string }
export interface ATSCheck {
  job: { id: string; title: string; company: string }; cv_id: string | null;
  keywords: { keyword: string; in_profile: boolean; in_cv: boolean | null }[]; found: number; total: number;
  coverage: number | null; title_match: boolean; tips: string[]; note: string;
}
export interface Roadmap {
  jobs_considered: number; note: string; role_search_suggestions: string[];
  strengths: { skill: string; jobs: number }[];
  plan: { period: string; items: { skill: string; jobs: number; share: number; steps: string[];
    examples: { id: string; title: string; company: string; url: string }[] }[] }[];
}

export interface NotificationItem { id: string; type: string; title: string; body: string | null; link: string | null; read: boolean; created_at: string }
export interface NotificationsPage {
  items: NotificationItem[]; total: number; unread: number;
  email: { configured: boolean; last: { status: string; error: string | null; at: string } | null };
}
export type Frequency = "every_3h" | "every_6h" | "every_12h" | "daily" | "weekly";
export interface Schedule {
  id: string; name: string; frequency: Frequency; run_hour_local: number | null; run_weekday: number | null;
  categories: string[]; queries: string[]; source_keys: string[]; steps: Record<string, boolean>; enabled: boolean;
  next_run_at: string | null; last_run_at: string | null; last_status: string | null;
  last_run: { status: string; summary: Record<string, number | string>; warnings: string[]; error: string | null; finished_at: string | null } | null;
}
export interface SavedSearchItem {
  id: string; name: string; query: string | null; filters: Record<string, unknown>; alerts_enabled: boolean;
  last_alerted_at: string | null; created_at: string;
}

// ---- Admin (Phase 11)
export interface AdminOverview {
  users: { total: number; active_7d: number; disabled: number; admins: number };
  jobs: { listed: number; by_status: Record<string, number>; duplicates: number; new_24h: number };
  sources: { enabled: number; total: number; failing: string[] };
  runs_24h: Record<string, number>;
  errors_7d: number; email_failures_7d: number; profiles: number; applications: number;
}
export interface AdminHealth {
  database: { ok: boolean; size_bytes?: number; postgres?: string; pgvector?: string; connections?: number; migration?: string | null; error?: string };
  tables: { name: string; rows: number; size_bytes: number }[];
  redis: { ok: boolean; used_memory?: string; error?: string };
  background: { last_runs: Record<string, string | null>; note: string };
}
export interface AdminUser {
  id: string; email: string; full_name: string | null; role: "user" | "admin"; is_active: boolean; auth_provider: string;
  created_at: string; last_login_at: string | null; ai_consent: boolean; profiles: number; applications: number; is_you: boolean;
}
export interface Paged<T> { total: number; page: number; items: T[] }
export interface Quota { unit: string; period: "day" | "month"; used: number; limit: number | null; remaining: number | null; exceeded: boolean }
export interface Integration {
  key: string; name: string; category: string; env_vars: string[]; used_for: string; optional: boolean;
  configured: boolean; enabled: boolean; status: string; last_checked_at: string | null; last_error: string | null;
  live_check: boolean; quota: Quota | null; provider_reported: Record<string, string | number | null> | null;
  sources: { key: string; name: string; enabled: boolean; status: string; last_success_at: string | null; last_error: string | null }[];
  model?: string; models?: string[];
}
export interface AdminRun {
  id: string; agent: string; trigger: string; status: string; user: string | null; started_at: string; finished_at: string | null;
  items_processed: number; tokens_used: number; error: string | null; warnings: string[]; source: string | null;
  input?: Record<string, unknown>; output_summary?: Record<string, unknown>;
}
export interface AdminRuns extends Paged<AdminRun> { by_agent: Record<string, Record<string, number>>; agents: string[] }
export interface DupJob { id: string; title: string; company: string; location: string | null; source: string | null; source_url: string; discovered_at: string }
export interface ErrorItem { kind: "server" | "agent" | "source" | "email"; at: string; title: string; detail: string | null; traceback?: string | null; id: string }
export interface AuditItem { id: string; at: string; action: string; user: string | null; entity_type: string | null; entity_id: string | null; ip_address: string | null; details: Record<string, unknown> }
