"use client";
import useSWR from "swr";
import { useEffect, useState } from "react";
import { fetcher, send } from "@/lib/api";
import { useUser } from "@/lib/auth";
import type { Preferences, User, WeightKey } from "@/lib/types";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

const WEIGHT_LABELS: Record<WeightKey, string> = {
  technical_skills: "Technical skills", experience: "Relevant experience", education: "Education",
  industry: "Industry relevance", location: "Location and work eligibility", seniority: "Seniority and role fit",
};
const DEFAULT_WEIGHTS: Record<WeightKey, number> = { technical_skills: 25, experience: 25, education: 10, industry: 15, location: 15, seniority: 10 };

function Status({ msg }: { msg: { ok: boolean; text: string } | null }) {
  if (!msg) return null;
  return <span role="status" className={msg.ok ? "text-sm text-primary" : "text-sm text-danger"}>{msg.text}</span>;
}

function AccountCard({ user, onSaved }: { user: User; onSaved: () => void }) {
  const [name, setName] = useState(user.full_name ?? "");
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  async function save(patch: Partial<User>) {
    setMsg(null);
    try { await send("/me", "PATCH", patch); onSaved(); setMsg({ ok: true, text: "Saved" }); }
    catch (e) { setMsg({ ok: false, text: (e as Error).message }); }
  }
  return (
    <Card>
      <CardHeader><CardTitle>Account</CardTitle></CardHeader>
      <CardContent className="space-y-5">
        <div className="grid gap-4 sm:grid-cols-2">
          <div className="space-y-1.5"><Label htmlFor="name">Full name</Label><Input id="name" value={name} maxLength={200} onChange={(e) => setName(e.target.value)} /></div>
          <div className="space-y-1.5"><Label>Email</Label><Input value={user.email} disabled /></div>
        </div>
        <div className="flex items-center gap-3"><Button size="sm" onClick={() => save({ full_name: name })}>Save name</Button><Status msg={msg} /></div>
        <div className="rounded-lg border border-border p-4">
          <label className="flex items-start gap-3 text-sm">
            <input type="checkbox" className="mt-1 size-4 accent-[var(--primary)]" checked={user.ai_processing_consent}
              onChange={(e) => save({ ai_processing_consent: e.target.checked })} />
            <span><span className="font-medium">Allow AI processing of my CV</span><br />
              <span className="text-muted">When on, your CV text and profile are sent to Anthropic&apos;s Claude API to extract your profile, explain matches and draft documents. Anthropic does not train on API data. When off, GreenHire uses on-server rule-based parsing only and never sends your CV out.</span>
              {user.ai_consent_at && <span className="mt-1 block text-xs text-muted">Consent given {new Date(user.ai_consent_at).toLocaleString()}</span>}</span>
          </label>
        </div>
      </CardContent>
    </Card>
  );
}

function WeightsCard() {
  const { data, mutate } = useSWR<Preferences>("/me/preferences", fetcher);
  const [w, setW] = useState<Record<WeightKey, number> | null>(null);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  useEffect(() => { if (data && !w) setW(data.scoring_weights); }, [data, w]);
  if (!w) return <Card className="p-5 text-sm text-muted">Loading…</Card>;
  const total = Object.values(w).reduce((a, b) => a + b, 0);
  async function save() {
    setMsg(null);
    try { await send("/me/preferences", "PATCH", { scoring_weights: w }); await mutate(); setMsg({ ok: true, text: "Weights saved" }); }
    catch (e) { setMsg({ ok: false, text: (e as Error).message }); }
  }
  return (
    <Card>
      <CardHeader><CardTitle>CV matching weights</CardTitle><span className={total === 100 ? "text-sm text-primary" : "text-sm text-danger"}>Total {total}%</span></CardHeader>
      <CardContent className="space-y-4">
        <p className="text-sm text-muted">How much each factor counts toward your 0 to 100 match score. They must add up to 100.</p>
        {(Object.keys(WEIGHT_LABELS) as WeightKey[]).map((k) => (
          <div key={k} className="grid grid-cols-[1fr_auto] items-center gap-x-4 gap-y-1 sm:grid-cols-[220px_1fr_64px]">
            <Label htmlFor={`w-${k}`}>{WEIGHT_LABELS[k]}</Label>
            <input id={`w-${k}`} type="range" min={0} max={60} value={w[k]} className="col-span-2 sm:col-span-1 accent-[var(--primary)] order-3 sm:order-none"
              onChange={(e) => setW({ ...w, [k]: Number(e.target.value) })} />
            <span className="text-right text-sm tabular-nums">{w[k]}%</span>
          </div>
        ))}
        <div className="flex flex-wrap items-center gap-3">
          <Button size="sm" onClick={save} disabled={total !== 100}>Save weights</Button>
          <Button size="sm" variant="secondary" onClick={() => setW(DEFAULT_WEIGHTS)}>Reset to defaults</Button>
          <Status msg={msg} />
        </div>
      </CardContent>
    </Card>
  );
}

function DangerCard({ email }: { email: string }) {
  const [confirm, setConfirm] = useState("");
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  async function del() {
    try { await send("/me", "DELETE", { confirm_email: confirm }); window.location.href = "/"; }
    catch (e) { setMsg({ ok: false, text: (e as Error).message }); }
  }
  return (
    <Card className="border-danger/40">
      <CardHeader><CardTitle className="text-danger">Delete account</CardTitle></CardHeader>
      <CardContent className="space-y-3">
        <p className="text-sm text-muted">Permanently deletes your account, profiles, uploaded CVs, saved jobs, applications and notifications. This cannot be undone.</p>
        <div className="space-y-1.5 max-w-sm"><Label htmlFor="confirm">Type <span className="font-mono">{email}</span> to confirm</Label>
          <Input id="confirm" value={confirm} onChange={(e) => setConfirm(e.target.value)} /></div>
        <div className="flex items-center gap-3"><Button variant="danger" size="sm" disabled={confirm.toLowerCase() !== email.toLowerCase()} onClick={del}>Delete my account</Button><Status msg={msg} /></div>
      </CardContent>
    </Card>
  );
}

export default function SettingsPage() {
  const { user, mutate } = useUser();
  if (!user) return null;
  return (
    <>
      <PageHeader title="Settings" description="Your account, privacy and how jobs are scored for you." />
      <div className="grid gap-6 max-w-3xl">
        <AccountCard user={user} onSaved={() => mutate()} />
        <WeightsCard />
        <DangerCard email={user.email} />
      </div>
    </>
  );
}
