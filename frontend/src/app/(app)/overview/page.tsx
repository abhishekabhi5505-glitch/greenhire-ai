"use client";
import useSWR from "swr";
import Link from "next/link";
import { CheckCircle2, XCircle } from "lucide-react";
import { fetcher } from "@/lib/api";
import type { Health, Source } from "@/lib/types";
import { PageHeader } from "@/components/page-header";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { NotBuiltYet } from "@/components/not-built";
import { useUser } from "@/lib/auth";

const INTEGRATION_LABEL: Record<string, string> = {
  anthropic: "Anthropic Claude", tavily: "Tavily search", serpapi: "SerpAPI (Google Jobs)", reliefweb: "ReliefWeb appname",
  adzuna: "Adzuna API", supabase_auth: "Supabase Auth", email_smtp: "Email (SMTP)", email_resend: "Email (Resend)",
};

export default function OverviewPage() {
  const { user } = useUser();
  const health = useSWR<Health>("/health", fetcher);
  const sources = useSWR<Source[]>("/sources", fetcher);
  const live = sources.data?.filter((s) => s.status === "fully_integrated" || s.status === "partially_integrated").length ?? 0;

  return (
    <>
      <PageHeader title="Overview" description="System status today. Job, match and application metrics appear here once discovery is running." />
      <div className="grid gap-4 md:grid-cols-3">
        <Card>
          <CardHeader><CardTitle>System</CardTitle>
            {health.data && <Badge tone={health.data.status === "ok" ? "success" : "warning"}>{health.data.status}</Badge>}</CardHeader>
          <CardContent className="space-y-2 text-sm">
            {health.error && <p className="text-danger">Backend unreachable.</p>}
            {health.data && Object.entries(health.data.checks).map(([k, v]) => (
              <div key={k} className="flex items-center gap-2 capitalize">
                {v.ok ? <CheckCircle2 className="size-4 text-primary" /> : <XCircle className="size-4 text-danger" />}{k}
              </div>
            ))}
          </CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle>Job sources</CardTitle>{user?.role === "admin" && <Link href="/admin" className="text-xs text-primary">View registry</Link>}</CardHeader>
          <CardContent>
            <p className="text-3xl font-semibold">{sources.data ? live : "–"}<span className="text-base font-normal text-muted"> / {sources.data?.length ?? "–"}</span></p>
            <p className="mt-1 text-sm text-muted">sources currently able to return jobs</p>
          </CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle>External services</CardTitle></CardHeader>
          <CardContent className="space-y-1.5 text-sm">
            {health.data && Object.entries(health.data.integrations_configured).map(([k, ok]) => (
              <div key={k} className="flex items-center justify-between gap-2">
                <span>{INTEGRATION_LABEL[k] ?? k}</span>
                <Badge tone={ok ? "success" : "neutral"}>{ok ? "Configured" : "Not configured"}</Badge>
              </div>
            ))}
          </CardContent>
        </Card>
      </div>
      <div className="mt-6"><NotBuiltYet phase={2} what="Job, match and application analytics (jobs by country, industry, source, arrangement and more) are built in Phase 2, backed by real database counts." /></div>
    </>
  );
}
