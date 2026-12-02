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
