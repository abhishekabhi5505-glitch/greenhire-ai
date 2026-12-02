"use client";
import Link from "next/link";
import useSWR from "swr";
import { fetcher } from "@/lib/api";
import type { AdminHealth, AdminOverview } from "@/lib/types";
import { bytes, when } from "@/components/admin/admin-tabs";
import { StatTile } from "@/components/dashboard/stat-tile";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

const STATUS_LABEL: Record<string, string> = {
  verified_open: "Verified open", open_unverified: "Open, not yet verified", closing_soon: "Closing soon",
  expired: "Expired", removed: "Removed", verification_required: "Needs checking",
};

function Ok({ ok, label }: { ok: boolean; label: string }) {
  return <Badge tone={ok ? "success" : "danger"}>{label}: {ok ? "OK" : "Down"}</Badge>;
}

export default function AdminOverviewPage() {
  const { data: o } = useSWR<AdminOverview>("/admin/overview", fetcher, { refreshInterval: 60000 });
  const { data: h } = useSWR<AdminHealth>("/admin/health", fetcher, { refreshInterval: 60000 });
  const runs = o?.runs_24h ?? {};
  return (
    <div className="space-y-6">
      <section aria-labelledby="counts" className="space-y-3">
        <h2 id="counts" className="sr-only">Counts</h2>
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          <StatTile label="Users" value={o?.users.total} hint={o ? `${o.users.active_7d} signed in this week` : undefined} href="/admin/users" />
          <StatTile label="Jobs listed" value={o?.jobs.listed} hint={o ? `${o.jobs.new_24h} new in 24 hours` : undefined} />
          <StatTile label="Linked duplicates" value={o?.jobs.duplicates} href="/admin/jobs" />
          <StatTile label="Sources on" value={o?.sources.enabled} hint={o ? `of ${o.sources.total} in the registry` : undefined} href="/admin/sources" />
          <StatTile label="Agent runs, 24 hours" value={o ? Object.values(runs).reduce((a, b) => a + b, 0) : undefined}
            hint={o ? `${runs.failed ?? 0} failed, ${runs.partial ?? 0} with warnings` : undefined} href="/admin/runs" />
          <StatTile label="Server errors, 7 days" value={o?.errors_7d} href="/admin/errors" />
          <StatTile label="Emails not sent, 7 days" value={o?.email_failures_7d} href="/admin/errors" />
          <StatTile label="Tracked applications" value={o?.applications} hint={o ? `${o.profiles} candidate profiles` : undefined} />
        </div>
        {!!o?.sources.failing.length && (
          <Card className="border-warning/50 p-4 text-sm">
            <p className="font-medium">Sources failing right now</p>
            <p className="mt-1 text-muted">{o.sources.failing.join(", ")}. See <Link className="text-primary underline" href="/admin/errors">Errors</Link> for the messages.</p>
          </Card>
        )}
      </section>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader><CardTitle>Jobs by status</CardTitle></CardHeader>
          <CardContent>
            {!o ? <p className="text-sm text-muted">Loading…</p> : (
              <table className="w-full text-sm">
                <tbody>
                  {Object.entries(o.jobs.by_status).sort((a, b) => b[1] - a[1]).map(([k, v]) => (
                    <tr key={k} className="border-b border-border last:border-0">
                      <td className="py-2">{STATUS_LABEL[k] ?? k}</td>
                      <td className="py-2 text-right tabular-nums">{v.toLocaleString()}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader><CardTitle>System health</CardTitle></CardHeader>
          <CardContent className="space-y-4 text-sm">
            {!h ? <p className="text-muted">Loading…</p> : (
              <>
                <div className="flex flex-wrap gap-2">
                  <Ok ok={h.database.ok} label="Database" />
                  <Ok ok={h.redis.ok} label="Redis" />
                </div>
                <dl className="grid grid-cols-2 gap-x-4 gap-y-1">
                  <dt className="text-muted">Database size</dt><dd className="tabular-nums">{bytes(h.database.size_bytes)}</dd>
                  <dt className="text-muted">Postgres</dt><dd>{h.database.postgres ?? "–"}</dd>
                  <dt className="text-muted">pgvector</dt><dd>{h.database.pgvector ?? "Not installed"}</dd>
                  <dt className="text-muted">Connections</dt><dd className="tabular-nums">{h.database.connections ?? "–"}</dd>
                  <dt className="text-muted">Migration</dt><dd className="truncate font-mono text-xs leading-5">{h.database.migration ?? "–"}</dd>
                  <dt className="text-muted">Redis memory</dt><dd>{h.redis.used_memory ?? "–"}</dd>
                </dl>
                <div>
                  <p className="font-medium">Background work</p>
                  <dl className="mt-1 grid grid-cols-2 gap-x-4 gap-y-1">
                    {Object.entries(h.background.last_runs).map(([k, v]) => (
                      <div key={k} className="contents"><dt className="text-muted">Last {k} run</dt><dd>{when(v)}</dd></div>
                    ))}
                  </dl>
                  <p className="mt-2 text-xs text-muted">{h.background.note}</p>
                </div>
              </>
            )}
          </CardContent>
        </Card>
      </div>

      {h && h.tables.length > 0 && (
        <Card>
          <CardHeader><CardTitle>Largest tables</CardTitle></CardHeader>
          <CardContent className="overflow-x-auto">
            <table className="w-full min-w-[24rem] text-sm">
              <thead><tr className="text-left text-xs text-muted"><th className="py-2 font-medium">Table</th><th className="py-2 text-right font-medium">Rows</th><th className="py-2 text-right font-medium">Size on disk</th></tr></thead>
              <tbody>
                {h.tables.map((t) => (
                  <tr key={t.name} className="border-t border-border">
                    <td className="py-2 font-mono text-xs">{t.name}</td>
                    <td className="py-2 text-right tabular-nums">{t.rows.toLocaleString()}</td>
                    <td className="py-2 text-right tabular-nums">{bytes(t.size_bytes)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
