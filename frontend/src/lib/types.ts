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
