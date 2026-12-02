"use client";
import useSWR from "swr";
import { useState } from "react";
import { fetcher } from "@/lib/api";
import type { AdminRun, AdminRuns } from "@/lib/types";
import { Pager, when } from "@/components/admin/admin-tabs";
import { Badge, type Tone } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { Label } from "@/components/ui/label";

const SIZE = 50;
const TONE: Record<string, Tone> = { succeeded: "success", partial: "warning", failed: "danger", running: "info", queued: "neutral" };
const select = "h-10 w-full max-w-full min-w-0 rounded-lg border border-border bg-surface px-3 text-sm";

function duration(r: AdminRun) {
  if (!r.finished_at) return null;
  const s = Math.round((new Date(r.finished_at).getTime() - new Date(r.started_at).getTime()) / 1000);
  return s < 60 ? `${s}s` : `${Math.floor(s / 60)}m ${s % 60}s`;
}

function Detail({ id }: { id: string }) {
  const { data } = useSWR<AdminRun>(`/admin/runs/${id}`, fetcher);
  if (!data) return <p className="text-xs text-muted">Loading…</p>;
  return (
    <div className="grid gap-2 md:grid-cols-2">
      <div><p className="text-xs font-medium text-muted">Input</p><pre className="mt-1 max-h-60 overflow-auto rounded-lg bg-surface-2 p-2 text-xs">{JSON.stringify(data.input, null, 2)}</pre></div>
      <div><p className="text-xs font-medium text-muted">Output</p><pre className="mt-1 max-h-60 overflow-auto rounded-lg bg-surface-2 p-2 text-xs">{JSON.stringify(data.output_summary, null, 2)}</pre></div>
    </div>
  );
}

export default function AdminRunsPage() {
  const [agent, setAgent] = useState(""), [status, setStatus] = useState(""), [days, setDays] = useState("7");
  const [page, setPage] = useState(1), [open, setOpen] = useState<string | null>(null);
  const params = new URLSearchParams({ page: String(page), size: String(SIZE), days });
  if (agent) params.set("agent", agent);
  if (status) params.set("status", status);
  const { data } = useSWR<AdminRuns>(`/admin/runs?${params}`, fetcher, { refreshInterval: 30000 });
  const reset = (fn: (v: string) => void) => (e: React.ChangeEvent<HTMLSelectElement>) => { fn(e.target.value); setPage(1); };

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <div><Label htmlFor="run-agent">Agent</Label>
          <select id="run-agent" className={select} value={agent} onChange={reset(setAgent)}>
            <option value="">All agents</option>{data?.agents.map((a) => <option key={a} value={a}>{a}</option>)}</select></div>
        <div><Label htmlFor="run-status">Status</Label>
          <select id="run-status" className={select} value={status} onChange={reset(setStatus)}>
            <option value="">Any status</option>{["succeeded", "partial", "failed", "running"].map((s) => <option key={s} value={s}>{s}</option>)}</select></div>
        <div><Label htmlFor="run-days">Period</Label>
          <select id="run-days" className={select} value={days} onChange={reset(setDays)}>
            <option value="1">Last 24 hours</option><option value="7">Last 7 days</option><option value="30">Last 30 days</option></select></div>
      </div>

      {data && Object.keys(data.by_agent).length > 0 && (
        <Card className="overflow-x-auto p-4">
          <table className="w-full min-w-[28rem] text-sm">
            <caption className="mb-2 text-left text-xs text-muted">Runs by agent in this period</caption>
            <thead><tr className="text-left text-xs text-muted"><th className="py-1 font-medium">Agent</th><th className="py-1 text-right font-medium">Succeeded</th><th className="py-1 text-right font-medium">With warnings</th><th className="py-1 text-right font-medium">Failed</th></tr></thead>
            <tbody>
              {Object.entries(data.by_agent).map(([a, s]) => (
                <tr key={a} className="border-t border-border">
                  <td className="py-1.5">{a}</td>
                  <td className="py-1.5 text-right tabular-nums">{s.succeeded ?? 0}</td>
                  <td className="py-1.5 text-right tabular-nums">{s.partial ?? 0}</td>
                  <td className={`py-1.5 text-right tabular-nums ${s.failed ? "font-medium text-danger" : ""}`}>{s.failed ?? 0}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}

      <p className="text-sm text-muted" aria-live="polite">{data ? `${data.total} run${data.total === 1 ? "" : "s"}` : "Loading…"}</p>
      <ul className="space-y-2">
        {data?.items.map((r) => (
          <li key={r.id}>
            <Card className="p-4">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div className="min-w-0">
                  <p className="text-sm font-medium">{r.agent}{r.source && <span className="text-muted"> · {r.source}</span>}</p>
                  <p className="text-xs text-muted">{when(r.started_at)} · {r.trigger}{r.user ? ` · ${r.user}` : ""}{duration(r) ? ` · took ${duration(r)}` : ""} · {r.items_processed} item{r.items_processed === 1 ? "" : "s"}{r.tokens_used ? ` · ${r.tokens_used.toLocaleString()} tokens` : ""}</p>
                </div>
                <div className="flex items-center gap-2">
                  <Badge tone={TONE[r.status] ?? "neutral"}>{r.status}</Badge>
                  <button className="text-sm text-primary underline" aria-expanded={open === r.id} onClick={() => setOpen(open === r.id ? null : r.id)}>{open === r.id ? "Hide" : "Details"}</button>
                </div>
              </div>
              {r.error && <p className="mt-2 break-words text-sm text-danger">{r.error}</p>}
              {r.warnings.length > 0 && <ul className="mt-2 list-disc pl-5 text-xs text-muted">{r.warnings.slice(0, 5).map((w, i) => <li key={i}>{w}</li>)}</ul>}
              {open === r.id && <div className="mt-3"><Detail id={r.id} /></div>}
            </Card>
          </li>
        ))}
      </ul>
      {data && <Pager page={page} total={data.total} size={SIZE} onPage={setPage} />}
    </div>
  );
}
