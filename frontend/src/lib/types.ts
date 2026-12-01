export type SourceStatus = "fully_integrated" | "partially_integrated" | "awaiting_credentials" | "unavailable" | "temporarily_failing";

export interface Source {
  key: string; name: string; kind: string; region: string; status: SourceStatus; status_reason: string | null;
  enabled: boolean; access_method: string | null; credential_env_vars: string[]; homepage_url: string | null;
  last_success_at: string | null; last_error: string | null; jobs_found_total: number;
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
