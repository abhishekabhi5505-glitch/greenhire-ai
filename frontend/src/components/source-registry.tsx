"use client";
import useSWR from "swr";
import { ExternalLink, Play } from "lucide-react";
import { useMemo, useState } from "react";
import { fetcher, send } from "@/lib/api";
import type { Source, SourceStatus } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { SourceStatusBadge, SOURCE_STATUS_LABEL } from "@/components/source-status-badge";
import { cn } from "@/lib/utils";

const REGION_LABEL: Record<string, string> = { global: "Global", india: "India", org: "NGO / Multilateral", company: "Employers" };

export function SourceRegistry() {
  const { data, error, isLoading, mutate } = useSWR<Source[]>("/sources", fetcher);
  const [notice, setNotice] = useState<{ text: string; bad?: boolean } | null>(null);
  const [busy, setBusy] = useState("");
  const [dedupeNote, setDedupeNote] = useState("");

  async function act(key: string, fn: () => Promise<unknown>, ok: string) {
    setBusy(key); setNotice(null); setDedupeNote("");
    try { await fn(); setNotice({ text: ok }); await mutate(); }
    catch (e) { setNotice({ text: (e as Error).message, bad: true }); }
    finally { setBusy(""); }
  }
  const runDiscovery = (sources: string[]) => act(sources[0] ?? "all",
    () => send("/discovery/run", "POST", { sources, force: true }),
    "Discovery started in the background. Refresh in a minute to see new jobs and the run time here.");
  const toggle = (s: Source) => act(s.key, () => send(`/sources/${s.key}`, "PATCH", { enabled: !s.enabled }),
    `${s.name} ${s.enabled ? "disabled" : "enabled"}.`);
  const usable = (s: Source) => s.status !== "unavailable" && s.status !== "awaiting_credentials";
  const [q, setQ] = useState("");
  const [status, setStatus] = useState<SourceStatus | "all">("all");
  const rows = useMemo(() => (data ?? []).filter((s) =>
    (status === "all" || s.status === status) && s.name.toLowerCase().includes(q.toLowerCase())), [data, q, status]);
  const counts = useMemo(() => (data ?? []).reduce<Record<string, number>>((a, s) => ((a[s.status] = (a[s.status] ?? 0) + 1), a), {}), [data]);

  if (error) return <Card className="p-5 text-sm text-danger">Could not load the source registry: {String(error.message)}. Is the backend running?</Card>;
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2">
        {(["all", "fully_integrated", "partially_integrated", "awaiting_credentials", "temporarily_failing", "unavailable"] as const).map((s) => (
          <button key={s} onClick={() => setStatus(s)}
            className={cn("rounded-full border px-3 py-1 text-xs", status === s ? "border-primary bg-primary-soft text-primary" : "border-border text-muted hover:text-foreground")}>
            {s === "all" ? `All (${data?.length ?? 0})` : `${SOURCE_STATUS_LABEL[s]} (${counts[s] ?? 0})`}
          </button>
        ))}
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <Input placeholder="Filter sources by name" value={q} onChange={(e) => setQ(e.target.value)} className="max-w-sm" />
        <div className="ml-auto flex flex-wrap gap-2">
          <Button size="sm" disabled={!!busy} onClick={() => runDiscovery([])}><Play className="size-4" />Run discovery on all enabled sources</Button>
          <Button size="sm" variant="secondary" disabled={!!busy} onClick={() => act("verify", () => send("/verification/run", "POST", { limit: 50 }),
            "Checking up to 50 jobs that haven't been checked in 3 days. Results show on each job page.")}>Check if jobs are still open</Button>
          <Button size="sm" variant="secondary" disabled={!!busy} onClick={() => act("dedupe", async () => {
            const r = await send<{ duplicates_linked: number }>("/dedupe/run", "POST");
            setDedupeNote(`Linked ${r.duplicates_linked} duplicate listing${r.duplicates_linked === 1 ? "" : "s"}.`);
          }, "Duplicate check finished.")}>Link duplicate listings</Button>
          <Button size="sm" variant="secondary" disabled={!!busy} onClick={() => act("companies", async () => {
            const r = await send<{ jobs_linked: number; contacts_added: number }>("/companies/sync", "POST");
            setDedupeNote(`${r.jobs_linked} jobs linked to companies, ${r.contacts_added} published contacts added.`);
          }, "Company database updated.")}>Update company database</Button>
          <Button size="sm" variant="secondary" disabled={!!busy} onClick={() => act("research", () => send("/companies/research/run", "POST", { limit: 30 }),
            "Researching up to 30 companies in the background: websites, careers pages and job boards.")}>Research companies</Button>
        </div>
      </div>
      {notice && <p role="status" className={cn("text-sm", notice.bad ? "text-danger" : "text-muted")}>{notice.text} {!notice.bad && dedupeNote}</p>}
      <Card className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="text-left text-xs text-muted border-b border-border">
            <tr><th className="px-4 py-3 font-medium">Source</th><th className="px-4 py-3 font-medium">Region</th>
              <th className="px-4 py-3 font-medium">Status</th><th className="px-4 py-3 font-medium">Access method and notes</th><th className="px-4 py-3 font-medium">Runs</th></tr>
          </thead>
          <tbody>
            {isLoading && <tr><td colSpan={5} className="px-4 py-6 text-muted">Loading…</td></tr>}
            {rows.map((s) => (
              <tr key={s.key} className="border-b border-border last:border-0 align-top">
                <td className="px-4 py-3 font-medium">
                  {s.homepage_url ? <a href={s.homepage_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 hover:text-primary">{s.name}<ExternalLink className="size-3" /></a> : s.name}
                </td>
                <td className="px-4 py-3 text-muted whitespace-nowrap">{REGION_LABEL[s.region] ?? s.region}</td>
                <td className="px-4 py-3"><SourceStatusBadge status={s.status} /></td>
                <td className="px-4 py-3 text-muted max-w-xl"><div>{s.access_method}</div>{s.status_reason && <div className="mt-1 text-xs">{s.status_reason}</div>}
                  {s.terms_notes && <div className="mt-1 text-xs"><span className="font-medium">Terms:</span> {s.terms_notes}</div>}</td>
                <td className="px-4 py-3 text-xs text-muted min-w-48">
                  {usable(s) ? (
                    <div className="space-y-1.5">
                      <label className="flex items-center gap-2"><input type="checkbox" className="size-4 accent-[var(--primary)]" aria-label={`Enable ${s.name}`}
                        checked={s.enabled} disabled={busy === s.key} onChange={() => toggle(s)} />Enabled</label>
                      {s.enabled && <Button size="sm" variant="secondary" disabled={!!busy} onClick={() => runDiscovery([s.key])}>Run now</Button>}
                      <div>Last run: {s.last_run_at ? new Date(s.last_run_at).toLocaleString() : "never"}</div>
                      <div>Jobs found: {s.jobs_found_total}</div>
                      {s.last_error && <div className="text-danger">Last error: {s.last_error}</div>}
                    </div>
                  ) : "Not runnable"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  );
}
