"use client";
import useSWR from "swr";
import { useState } from "react";
import { fetcher, send } from "@/lib/api";
import type { Integration } from "@/lib/types";
import { when } from "@/components/admin/admin-tabs";
import { Badge, type Tone } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

const STATUS: Record<string, [string, Tone]> = {
  ok: ["Working", "success"], error: ["Check failed", "danger"], unchecked: ["Key set, not checked", "info"],
  not_configured: ["Not configured", "neutral"],
};
const REPORTED_LABEL: Record<string, string> = {
  plan_name: "Plan", searches_per_month: "Searches a month", this_month_usage: "Used this month",
  plan_searches_left: "Left on plan", total_searches_left: "Left in total", model: "Model", note: "Note",
};
const select = "h-10 w-full max-w-full min-w-0 rounded-lg border border-border bg-surface px-3 text-sm";

function QuotaForm({ p, onSave }: { p: Integration; onSave: (b: object) => Promise<void> }) {
  const q = p.quota!;
  const [limit, setLimit] = useState(q.limit?.toString() ?? ""), [period, setPeriod] = useState(q.period);
  const pct = q.limit ? Math.min(100, Math.round((q.used / q.limit) * 100)) : null;
  return (
    <div className="space-y-2">
      <p className="text-sm">
        <span className="font-medium tabular-nums">{q.used.toLocaleString()}</span> {q.unit} this {q.period}
        {q.limit !== null && <> of <span className="tabular-nums">{q.limit.toLocaleString()}</span></>}
        {q.exceeded && <Badge tone="danger" className="ml-2">Limit reached, calls paused</Badge>}
      </p>
      {pct !== null && (
        <div className="h-2 w-full overflow-hidden rounded-full bg-surface-2" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100} aria-label={`${p.name} usage`}>
          <div className={q.exceeded ? "h-full bg-danger" : pct > 80 ? "h-full bg-warning" : "h-full bg-primary"} style={{ width: `${pct}%` }} />
        </div>
      )}
      <form className="flex flex-wrap items-end gap-2" onSubmit={(e) => {
        e.preventDefault();
        onSave(limit.trim() ? { quota_limit: Number(limit), quota_period: period } : { clear_quota: true, quota_period: period });
      }}>
        <div className="w-36"><Label htmlFor={`limit-${p.key}`}>Limit ({q.unit})</Label>
          <Input id={`limit-${p.key}`} inputMode="numeric" pattern="[0-9]*" placeholder="No limit" value={limit} onChange={(e) => setLimit(e.target.value)} /></div>
        <div className="w-32"><Label htmlFor={`period-${p.key}`}>Per</Label>
          <select id={`period-${p.key}`} className={select} value={period} onChange={(e) => setPeriod(e.target.value as "day" | "month")}>
            <option value="day">Day</option><option value="month">Month</option></select></div>
        <Button size="sm" variant="secondary" type="submit">Save limit</Button>
      </form>
      <p className="text-xs text-muted">Counted from GreenHire&apos;s own records, so it only covers calls this app made. When the limit is reached, GreenHire stops calling {p.name} until the next {q.period}.</p>
    </div>
  );
}

function ProviderCard({ p, refresh }: { p: Integration; refresh: () => void }) {
  const [busy, setBusy] = useState(false), [msg, setMsg] = useState<string | null>(null);
  const [status, tone] = STATUS[p.status] ?? [p.status, "neutral" as Tone];
  async function run(fn: () => Promise<unknown>, ok?: string) {
    setBusy(true); setMsg(null);
    try { await fn(); if (ok) setMsg(ok); refresh(); }
    catch (e) { setMsg(e instanceof Error ? e.message : "Something went wrong"); }
    finally { setBusy(false); }
  }
  const save = (body: object) => run(() => send(`/admin/integrations/${p.key}`, "PATCH", body), "Saved");
  return (
    <Card>
      <CardHeader className="flex flex-row flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <CardTitle>{p.name}</CardTitle>
          <p className="mt-1 text-sm text-muted">{p.used_for}</p>
        </div>
        <div className="flex flex-wrap gap-1.5">
          <Badge tone={tone}>{status}</Badge>
          {!p.enabled && <Badge tone="warning">Turned off</Badge>}
          {p.optional && !p.configured && <Badge>Optional</Badge>}
        </div>
      </CardHeader>
      <CardContent className="space-y-4 text-sm">
        <p className="text-muted">Environment variables: {p.env_vars.map((v) => <code key={v} className="mr-1 rounded bg-surface-2 px-1 py-0.5 text-xs">{v}</code>)}</p>
        {p.last_error && <p role="alert" className="text-danger">{p.last_error}</p>}
        {p.last_checked_at && <p className="text-xs text-muted">Last checked {when(p.last_checked_at)}</p>}
        {p.provider_reported && (
          <dl className="grid grid-cols-2 gap-x-4 gap-y-1 rounded-lg bg-surface-2 p-3">
            {Object.entries(p.provider_reported).filter(([k]) => k !== "at").map(([k, v]) => (
              <div key={k} className="contents"><dt className="text-muted">{REPORTED_LABEL[k] ?? k}</dt><dd className="tabular-nums">{String(v ?? "–")}</dd></div>
            ))}
            {p.key === "serpapi" && <p className="col-span-2 text-xs text-muted">Reported by SerpAPI for this key, so it includes any other app using the same key.</p>}
          </dl>
        )}
        {p.models && (
          <div className="max-w-xs"><Label htmlFor="ai-model">Claude model</Label>
            <select id="ai-model" className={select} value={p.model} disabled={busy}
              onChange={(e) => save({ model: e.target.value })}>
              {p.models.map((m) => <option key={m} value={m}>{m}</option>)}</select>
            <p className="mt-1 text-xs text-muted">Used for CV parsing, AI drafts and the assistant. Run a check after changing it.</p>
          </div>
        )}
        {p.quota && p.configured && <QuotaForm p={p} onSave={save} />}
        {p.sources.length > 0 && (
          <details>
            <summary className="cursor-pointer text-muted">{p.sources.length === 1 ? "1 job source uses" : `${p.sources.length} job sources use`} this</summary>
            <ul className="mt-2 space-y-1">
              {p.sources.map((s) => (
                <li key={s.key} className="flex flex-wrap justify-between gap-2">
                  <span>{s.name}{!s.enabled && <span className="text-muted"> (off)</span>}</span>
                  <span className="text-xs text-muted">{s.last_error ? `Last error: ${s.last_error.slice(0, 80)}` : `Last success ${when(s.last_success_at)}`}</span>
                </li>
              ))}
            </ul>
          </details>
        )}
        <div className="flex flex-wrap gap-2">
          {p.configured && p.live_check && <Button size="sm" disabled={busy} onClick={() => run(() => send(`/admin/integrations/${p.key}/check`, "POST"))}>Check connection</Button>}
          {p.key === "email" && p.configured && <Button size="sm" variant="secondary" disabled={busy}
            onClick={() => run(async () => {
              const r = await send<{ sent: boolean; to: string; error: string | null }>("/admin/integrations/email/test", "POST");
              setMsg(r.sent ? `Test email sent to ${r.to}` : `Not sent: ${r.error}`);
            })}>Send test email to me</Button>}
          {p.configured && <Button size="sm" variant={p.enabled ? "ghost" : "secondary"} disabled={busy}
            onClick={() => save({ enabled: !p.enabled })}>{p.enabled ? "Turn off" : "Turn on"}</Button>}
        </div>
        {p.configured && !p.live_check && <p className="text-xs text-muted">{p.name} has no free check call. Its next run shows whether the key works.</p>}
        {msg && <p className="text-sm" aria-live="polite">{msg}</p>}
      </CardContent>
    </Card>
  );
}

export default function AdminIntegrationsPage() {
  const { data, mutate } = useSWR<Integration[]>("/admin/integrations", fetcher);
  if (!data) return <p className="text-sm text-muted">Loading…</p>;
  const missing = data.filter((p) => !p.configured && !p.optional);
  return (
    <div className="space-y-4">
      <Card className="p-4 text-sm text-muted">
        Keys are only read from environment variables on the server. This page never shows or stores them.
        {missing.length > 0 && <> Not configured yet: <span className="text-foreground">{missing.map((p) => p.name).join(", ")}</span>.</>}
      </Card>
      <div className="grid gap-4 xl:grid-cols-2">
        {data.map((p) => <ProviderCard key={p.key} p={p} refresh={() => mutate()} />)}
      </div>
    </div>
  );
}
