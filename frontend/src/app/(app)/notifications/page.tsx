"use client";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import useSWR, { useSWRConfig } from "swr";
import { Suspense, useState } from "react";
import { BellOff, Check, Play, Trash2 } from "lucide-react";
import { fetcher, send } from "@/lib/api";
import { CATEGORY_LABEL } from "@/lib/labels";
import type { Frequency, NotificationsPage, Preferences, SavedSearchItem, Schedule } from "@/lib/types";
import { PageHeader } from "@/components/page-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { cn } from "@/lib/utils";

const TABS = [
  { key: "inbox", label: "Notifications" }, { key: "schedules", label: "Scheduled runs" },
  { key: "searches", label: "Saved searches" }, { key: "settings", label: "Alert settings" },
] as const;
type Tab = (typeof TABS)[number]["key"];
const FREQ: Record<Frequency, string> = {
  every_3h: "Every 3 hours", every_6h: "Every 6 hours", every_12h: "Every 12 hours", daily: "Daily", weekly: "Weekly",
};
const DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
const when = (iso: string | null) => (iso ? new Date(iso).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" }) : "Not yet");
const select = "h-10 w-full max-w-full min-w-0 rounded-lg border border-border bg-surface px-3 text-sm";

function Inbox() {
  const { data, mutate } = useSWR<NotificationsPage>("/notifications", fetcher);
  const { mutate: global } = useSWRConfig();
  const refresh = () => { mutate(); global("/notifications/unread-count"); };
  if (!data) return <p className="text-sm text-muted">Loading…</p>;
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm text-muted" aria-live="polite">{data.unread} unread of {data.total}</p>
        {data.unread > 0 && <Button size="sm" variant="secondary" onClick={async () => { await send("/notifications/read-all", "POST"); refresh(); }}>
          <Check className="size-4" aria-hidden />Mark all read</Button>}
      </div>
      {!data.items.length && (
        <Card className="flex items-start gap-3 p-5 text-sm text-muted"><BellOff className="mt-0.5 size-4 shrink-0" aria-hidden />
          <p>Nothing yet. Alerts arrive here after a scheduled run finds matching jobs, when a follow-up is due, when a tracked job is about to close, or when a saved search has new jobs.</p></Card>
      )}
      <ul className="space-y-2">
        {data.items.map((n) => (
          <li key={n.id}>
            <Card className={cn("p-4", !n.read && "border-primary/40")}>
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div className="min-w-0">
                  <p className={cn("text-sm", !n.read && "font-semibold")}>{n.title}</p>
                  <p className="text-xs text-muted">{when(n.created_at)}</p>
                </div>
                <div className="flex gap-1">
                  {!n.read && <Button size="sm" variant="ghost" onClick={async () => { await send(`/notifications/${n.id}/read`, "POST"); refresh(); }}>Mark read</Button>}
                  <Button size="sm" variant="ghost" aria-label="Delete notification" onClick={async () => { await send(`/notifications/${n.id}`, "DELETE"); refresh(); }}><Trash2 className="size-4" aria-hidden /></Button>
                </div>
              </div>
              {n.body && <p className="mt-2 whitespace-pre-line text-sm text-muted">{n.body}</p>}
              {n.link && <Link href={n.link} className="mt-2 inline-block text-sm text-primary underline"
                onClick={() => !n.read && send(`/notifications/${n.id}/read`, "POST").then(refresh)}>Open</Link>}
            </Card>
          </li>
        ))}
      </ul>
    </div>
  );
}

function NewSchedule({ onDone }: { onDone: () => void }) {
  const [name, setName] = useState("Morning check"), [freq, setFreq] = useState<Frequency>("daily");
  const [hour, setHour] = useState("8"), [day, setDay] = useState("0"), [words, setWords] = useState("");
  const [cats, setCats] = useState<string[]>([]);
  const [err, setErr] = useState<string | null>(null);
  const toggle = (c: string) => setCats(cats.includes(c) ? cats.filter((x) => x !== c) : [...cats, c]);
  async function submit(e: React.FormEvent) {
    e.preventDefault(); setErr(null);
    try {
      await send("/schedules", "POST", {
        name, frequency: freq, run_hour_local: ["daily", "weekly"].includes(freq) ? Number(hour) : null,
        run_weekday: freq === "weekly" ? Number(day) : null, categories: cats,
        queries: words.split(",").map((w) => w.trim()).filter(Boolean),
      });
      onDone();
    } catch (e) { setErr((e as Error).message); }
  }
  return (
    <Card><CardHeader><CardTitle>New scheduled run</CardTitle></CardHeader>
      <CardContent>
        <form onSubmit={submit} className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-4">
            <div className="sm:col-span-2"><Label htmlFor="sn">Name</Label><Input id="sn" required value={name} onChange={(e) => setName(e.target.value)} /></div>
            <div><Label htmlFor="sf">How often</Label>
              <select id="sf" className={select} value={freq} onChange={(e) => setFreq(e.target.value as Frequency)}>
                {Object.entries(FREQ).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></div>
            {(freq === "daily" || freq === "weekly") && (
              <div><Label htmlFor="sh">At (your time)</Label>
                <select id="sh" className={select} value={hour} onChange={(e) => setHour(e.target.value)}>
                  {Array.from({ length: 24 }, (_, h) => <option key={h} value={h}>{String(h).padStart(2, "0")}:00</option>)}</select></div>
            )}
            {freq === "weekly" && (
              <div><Label htmlFor="sd">On</Label>
                <select id="sd" className={select} value={day} onChange={(e) => setDay(e.target.value)}>
                  {DAYS.map((d, i) => <option key={d} value={i}>{d}</option>)}</select></div>
            )}
          </div>
          <fieldset>
            <legend className="mb-1.5 text-sm font-medium">Only tell me about these sectors (optional)</legend>
            <div className="flex flex-wrap gap-1.5">
              {Object.entries(CATEGORY_LABEL).map(([k, v]) => (
                <button type="button" key={k} onClick={() => toggle(k)} aria-pressed={cats.includes(k)}
                  className={cn("rounded-full border px-2.5 py-0.5 text-xs", cats.includes(k) ? "border-primary bg-primary-soft text-primary" : "border-border text-muted")}>{v}</button>
              ))}
            </div>
          </fieldset>
          <div><Label htmlFor="sw">Words to look for (optional, comma separated)</Label>
            <Input id="sw" placeholder="MRV, soil carbon, BRSR" value={words} onChange={(e) => setWords(e.target.value)} /></div>
          <p className="text-xs text-muted">Each run fetches new jobs, links duplicates, checks which are still open, scores them against your profile and notifies you about matches above your alert threshold. Sectors and words only narrow what you are told about. Sources that ran recently are skipped until their minimum interval passes, so their limits are respected.</p>
          <Button>Create schedule</Button>
          {err && <p className="text-sm text-danger" role="alert">{err}</p>}
        </form>
      </CardContent></Card>
  );
}

function Schedules() {
  const { data, mutate } = useSWR<{ items: Schedule[]; max: number; timezone: string; worker_note: string }>("/schedules", fetcher, { refreshInterval: 15_000 });
  const [adding, setAdding] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  if (!data) return <p className="text-sm text-muted">Loading…</p>;
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm text-muted">Times are in {data.timezone}. {data.worker_note}</p>
        {data.items.length < data.max && <Button size="sm" variant="secondary" onClick={() => setAdding((v) => !v)}>{adding ? "Cancel" : "New schedule"}</Button>}
      </div>
      {msg && <p className="text-sm text-primary" role="status">{msg}</p>}
      {adding && <NewSchedule onDone={() => { setAdding(false); mutate(); }} />}
      {!data.items.length && !adding && <Card className="p-5 text-sm text-muted">No scheduled runs. Create one to have GreenHire look for new jobs and tell you about the ones that match.</Card>}
      {data.items.map((s) => (
        <Card key={s.id} className="p-4" data-schedule={s.name}>
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div className="min-w-0">
              <p className="font-medium">{s.name}</p>
              <p className="text-sm text-muted">{FREQ[s.frequency]}{s.run_hour_local != null && ` at ${String(s.run_hour_local).padStart(2, "0")}:00`}
                {s.frequency === "weekly" && s.run_weekday != null && ` on ${DAYS[s.run_weekday]}`}</p>
              <div className="mt-1.5 flex flex-wrap gap-1">
                {s.categories.map((c) => <Badge key={c} tone="info">{CATEGORY_LABEL[c] ?? c}</Badge>)}
                {s.queries.map((q) => <Badge key={q}>{q}</Badge>)}
              </div>
            </div>
            <div className="flex flex-wrap items-center gap-1.5">
              <label className="flex items-center gap-1.5 text-sm"><input type="checkbox" checked={s.enabled}
                onChange={async (e) => { await send(`/schedules/${s.id}`, "PATCH", { enabled: e.target.checked }); mutate(); }} />On</label>
              <Button size="sm" variant="secondary" onClick={async () => {
                try { await send(`/schedules/${s.id}/run`, "POST"); setMsg(`"${s.name}" started. Results appear here and in Notifications when it finishes.`); }
                catch (e) { setMsg((e as Error).message); }
              }}><Play className="size-3.5" aria-hidden />Run now</Button>
              <Button size="sm" variant="ghost" aria-label={`Delete ${s.name}`} onClick={async () => { await send(`/schedules/${s.id}`, "DELETE"); mutate(); }}><Trash2 className="size-4" aria-hidden /></Button>
            </div>
          </div>
          <dl className="mt-3 grid gap-2 text-sm sm:grid-cols-3">
            <div><dt className="text-xs text-muted">Next run</dt><dd>{s.enabled ? when(s.next_run_at) : "Paused"}</dd></div>
            <div><dt className="text-xs text-muted">Last run</dt><dd>{when(s.last_run_at)}{s.last_status && <> · <Badge tone={s.last_status === "succeeded" ? "success" : s.last_status === "failed" ? "danger" : "warning"}>{s.last_status}</Badge></>}</dd></div>
            {s.last_run?.summary && "new_jobs" in s.last_run.summary && (
              <div data-testid="last-run"><dt className="text-xs text-muted">Last result</dt>
                <dd>{String(s.last_run.summary.jobs_created ?? 0)} added from sources, {String(s.last_run.summary.new_jobs)} new for you
                  {s.last_run.summary.matches_above_threshold != null && `, ${s.last_run.summary.matches_above_threshold} above your threshold`}</dd></div>
            )}
          </dl>
          {!!s.last_run?.warnings?.length && <p className="mt-2 text-xs text-warning">Some sources had problems: {s.last_run.warnings.slice(0, 3).join("; ")}</p>}
        </Card>
      ))}
    </div>
  );
}

function Searches() {
  const { data, mutate } = useSWR<{ items: SavedSearchItem[] }>("/saved-searches", fetcher);
  if (!data) return <p className="text-sm text-muted">Loading…</p>;
  if (!data.items.length) return <Card className="p-5 text-sm text-muted">No saved searches. On any <Link className="underline" href="/jobs">jobs page</Link>, set your search and filters, then press &ldquo;Save search&rdquo;.</Card>;
  return (
    <ul className="space-y-2">
      {data.items.map((s) => (
        <li key={s.id}><Card className="flex flex-wrap items-center justify-between gap-3 p-4">
          <div className="min-w-0">
            <Link href={`/jobs?saved=${s.id}`} className="font-medium hover:text-primary">{s.name}</Link>
            <p className="text-xs text-muted">{s.query ? `"${s.query}"` : "No search words"}{Object.keys(s.filters).length ? ` · ${Object.keys(s.filters).length} filter(s)` : ""}</p>
          </div>
          <div className="flex items-center gap-2">
            <label className="flex items-center gap-1.5 text-sm"><input type="checkbox" checked={s.alerts_enabled}
              onChange={async (e) => { await send(`/saved-searches/${s.id}`, "PATCH", { alerts_enabled: e.target.checked }); mutate(); }} />Alert me about new jobs</label>
            <Button size="sm" variant="ghost" aria-label={`Delete ${s.name}`} onClick={async () => { await send(`/saved-searches/${s.id}`, "DELETE"); mutate(); }}><Trash2 className="size-4" aria-hidden /></Button>
          </div>
        </Card></li>
      ))}
    </ul>
  );
}

function AlertSettings() {
  const { data: prefs, mutate } = useSWR<Preferences>("/me/preferences", fetcher);
  const { data: inbox } = useSWR<NotificationsPage>("/notifications", fetcher);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  if (!prefs) return <p className="text-sm text-muted">Loading…</p>;
  async function save(body: Partial<Preferences>) {
    setMsg(null);
    try { await mutate(await send<Preferences>("/me/preferences", "PATCH", body), { revalidate: false }); setMsg({ ok: true, text: "Saved" }); }
    catch (e) { setMsg({ ok: false, text: (e as Error).message }); }
  }
  const email = inbox?.email;
  return (
    <Card><CardContent className="space-y-4 pt-5 text-sm">
      <label className="flex items-center gap-2"><input type="checkbox" checked={prefs.notify_in_app} onChange={(e) => save({ notify_in_app: e.target.checked })} />Show alerts in GreenHire</label>
      <div>
        <label className="flex items-center gap-2"><input type="checkbox" checked={prefs.notify_email} onChange={(e) => save({ notify_email: e.target.checked })} />Email alerts to my account address</label>
        <p className="mt-1 pl-6 text-xs text-muted">{email?.configured ? "Email is set up on this server." : "Email is not set up on this server yet (it needs Resend or SMTP settings), so alerts stay in the app for now."}
          {email?.last?.status === "failed" && ` The last email failed: ${email.last.error}.`}</p>
      </div>
      <div className="max-w-xs">
        <Label htmlFor="mm">Alert me about jobs with a match of at least</Label>
        <div className="flex items-center gap-2">
          <Input id="mm" type="number" min={0} max={100} defaultValue={prefs.min_match_for_alert}
            onBlur={(e) => Number(e.target.value) !== prefs.min_match_for_alert && save({ min_match_for_alert: Number(e.target.value) })} />
          <span className="text-muted">of 100</span>
        </div>
      </div>
      <div className="max-w-xs">
        <Label htmlFor="tz">Time zone for scheduled runs</Label>
        <Input id="tz" defaultValue={prefs.timezone} onBlur={(e) => e.target.value !== prefs.timezone && save({ timezone: e.target.value })} />
        <p className="mt-1 text-xs text-muted">For example Asia/Kolkata or Europe/Berlin.</p>
      </div>
      {msg && <p className={msg.ok ? "text-primary" : "text-danger"} role={msg.ok ? "status" : "alert"}>{msg.text}</p>}
    </CardContent></Card>
  );
}

function Tabs() {
  const params = useSearchParams();
  const router = useRouter();
  const tab = (TABS.find((t) => t.key === params.get("tab"))?.key ?? "inbox") as Tab;
  return (
    <>
      <div role="tablist" className="mb-6 flex gap-1 overflow-x-auto border-b border-border">
        {TABS.map((t) => (
          <button key={t.key} role="tab" aria-selected={tab === t.key} onClick={() => router.replace(`/notifications?tab=${t.key}`)}
            className={cn("-mb-px whitespace-nowrap border-b-2 px-3 py-2 text-sm",
              tab === t.key ? "border-primary font-medium text-primary" : "border-transparent text-muted hover:text-foreground")}>{t.label}</button>
        ))}
      </div>
      {tab === "inbox" && <Inbox />}
      {tab === "schedules" && <Schedules />}
      {tab === "searches" && <Searches />}
      {tab === "settings" && <AlertSettings />}
    </>
  );
}

export default function NotificationsPage() {
  return (
    <>
      <PageHeader title="Notifications" description="New matches from scheduled runs, follow-up reminders, closing deadlines on jobs you track, and saved-search alerts." />
      <Suspense fallback={null}><Tabs /></Suspense>
    </>
  );
}
