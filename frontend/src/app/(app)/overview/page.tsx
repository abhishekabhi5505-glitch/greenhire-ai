"use client";
import useSWR from "swr";
import Link from "next/link";
import { CheckCircle2, XCircle } from "lucide-react";
import { fetcher } from "@/lib/api";
import { useUser } from "@/lib/auth";
import type { Health, OverviewStats, Source } from "@/lib/types";
import { PageHeader } from "@/components/page-header";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { StatTile } from "@/components/dashboard/stat-tile";
import { BarChartCard } from "@/components/dashboard/bar-chart-card";

const INTEGRATION_LABEL: Record<string, string> = {
  anthropic: "Anthropic Claude", tavily: "Tavily search", serpapi: "SerpAPI (Google Jobs)", reliefweb: "ReliefWeb appname",
  adzuna: "Adzuna API", supabase_auth: "Supabase Auth", email_smtp: "Email (SMTP)", email_resend: "Email (Resend)",
};

function SystemPanel() {
  const { user } = useUser();
  const health = useSWR<Health>("/health", fetcher);
  const sources = useSWR<Source[]>("/sources", fetcher);
  const live = sources.data?.filter((s) => s.status === "fully_integrated" || s.status === "partially_integrated").length ?? 0;
  return (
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
          <p className="text-3xl font-semibold tabular-nums">{sources.data ? live : "–"}<span className="text-base font-normal text-muted"> / {sources.data?.length ?? "–"}</span></p>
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
  );
}

export default function OverviewPage() {
  const { data: s, error } = useSWR<OverviewStats>("/stats/overview", fetcher, { refreshInterval: 60_000 });
  const j = s?.jobs;
  const me = s?.me;
  const noJobs = s && j?.total === 0;
  const { user } = useUser();

  return (
    <>
      <PageHeader title="Overview" description="Every number here is counted live from the database. Nothing is estimated or pre-filled." />
      {error && <Card className="mb-6 p-4 text-sm text-danger">Couldn&apos;t load dashboard figures: {error.message}</Card>}
      {noJobs && (
        <Card className="mb-6 border-primary/30 bg-primary-soft/40 p-4 text-sm">
          No jobs have been collected yet. {user?.role === "admin"
            ? <>Open <Link className="underline" href="/admin/sources">Admin &gt; Sources</Link>, turn on a source such as Himalayas and click Run now. This dashboard fills in a minute or two later.</>
            : <>An admin needs to run discovery once from Admin &gt; Sources. This dashboard fills in automatically after that.</>}
        </Card>
      )}

      <section aria-labelledby="pool" className="space-y-3">
        <h2 id="pool" className="text-sm font-semibold text-muted">Job pool</h2>
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          <StatTile label="Jobs discovered" value={j?.total} href="/jobs" />
          <StatTile label="New today" value={j?.new_today} />
          <StatTile label="New this week" value={j?.new_this_week} />
          <StatTile label="Verified open" value={j?.verified_open} hint="Checked against the original posting" />
          <StatTile label="Remote" value={j?.remote} href="/jobs/remote" />
          <StatTile label="Hybrid" value={j?.hybrid} />
          <StatTile label="Onsite and field" value={j?.onsite} />
          <StatTile label="High match" value={j?.high_match} hint={s ? `${s.high_match_threshold}+ score for your profiles` : undefined} />
        </div>
      </section>

      <section aria-labelledby="mine" className="mt-6 space-y-3">
        <h2 id="mine" className="text-sm font-semibold text-muted">Your search</h2>
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
          <StatTile label="Saved jobs" value={me?.saved_jobs} />
          <StatTile label="Applications" value={me?.applications_submitted} href="/applications" />
          <StatTile label="Interviews" value={me?.interviews} />
          <StatTile label="Rejections" value={me?.rejections} />
          <StatTile label="Offers" value={me?.offers} />
        </div>
      </section>

      <section aria-labelledby="charts" className="mt-8 space-y-3">
        <h2 id="charts" className="text-sm font-semibold text-muted">Analytics</h2>
        <BarChartCard by="posted" title="Jobs by publication date (last 30 days)" orientation="columns" emptyText="No jobs published in the last 30 days yet." />
        <div className="grid gap-4 lg:grid-cols-2">
          <BarChartCard by="country" title="Jobs by country" emptyText="No jobs with a known country yet." />
          <BarChartCard by="industry" title="Jobs by sector" emptyText="No classified jobs yet." />
          <BarChartCard by="arrangement" title="Jobs by work arrangement" emptyText="No jobs yet." />
          <BarChartCard by="source" title="Jobs by source" emptyText="No jobs yet." />
          <BarChartCard by="experience" title="Jobs by experience level" emptyText="No jobs yet." />
          <BarChartCard by="application_status" title="Your applications by status" unit="applications" emptyText="You haven't tracked any applications yet." />
        </div>
      </section>

      <section aria-labelledby="sys" className="mt-8 space-y-3">
        <h2 id="sys" className="text-sm font-semibold text-muted">System status</h2>
        <SystemPanel />
      </section>
    </>
  );
}
