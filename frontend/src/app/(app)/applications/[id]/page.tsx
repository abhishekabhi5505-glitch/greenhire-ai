"use client";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import useSWR from "swr";
import { useEffect, useState } from "react";
import { ArrowLeft, ExternalLink, Trash2 } from "lucide-react";
import { fetcher, send } from "@/lib/api";
import type { AppDetail, Stage } from "@/lib/types";
import { PageHeader } from "@/components/page-header";
import { DraftButtons } from "@/components/toolkit/draft-buttons";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";

const dateInput = (iso: string | null) => (iso ? iso.slice(0, 10) : "");
const STAGE_NAME: Record<string, string> = {};

function eventText(e: AppDetail["events"][number]) {
  if (e.type === "stage_change") return `Moved from ${STAGE_NAME[e.from_stage ?? ""] ?? e.from_stage} to ${STAGE_NAME[e.to_stage ?? ""] ?? e.to_stage}`;
  if (e.type === "created") return `${e.note ?? "Added"}, in ${STAGE_NAME[e.to_stage ?? ""] ?? e.to_stage}`;
  return e.note ?? e.type;
}

function Details({ app, save }: { app: AppDetail; save: (body: Record<string, unknown>) => Promise<void> }) {
  const initial = {
    recruiter_name: app.recruiter_name ?? "", recruiter_email: app.recruiter_email ?? "",
    recruiter_linkedin: app.recruiter_linkedin ?? "", notes: app.notes ?? "", interview_feedback: app.interview_feedback ?? "",
    follow_up_at: dateInput(app.follow_up_at), applied_at: dateInput(app.applied_at),
  };
  const [f, setF] = useState(initial);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => setF(initial), [app]);
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => setF({ ...f, [k]: e.target.value });
  const toIso = (d: string) => (d ? new Date(`${d}T09:00:00`).toISOString() : null);
  return (
    <form className="space-y-4" onSubmit={(e) => {
      e.preventDefault();
      // Send only what changed, so an untouched date is not rewritten
      const body: Record<string, unknown> = {};
      (Object.keys(f) as (keyof typeof f)[]).forEach((k) => {
        if (f[k] === initial[k]) return;
        body[k] = k.endsWith("_at") ? toIso(f[k]) : (f[k].trim() || null);
      });
      save(body);
    }}>
      <div className="grid gap-3 sm:grid-cols-2">
        <div><Label htmlFor="ap">Applied on</Label><Input id="ap" type="date" value={f.applied_at} onChange={set("applied_at")} /></div>
        <div><Label htmlFor="fu">Follow up on</Label><Input id="fu" type="date" value={f.follow_up_at} onChange={set("follow_up_at")} /></div>
      </div>
      <fieldset className="grid gap-3 sm:grid-cols-3">
        <legend className="mb-1 text-xs font-medium uppercase tracking-wide text-muted">Recruiter (as you know them)</legend>
        <div><Label htmlFor="rn">Name</Label><Input id="rn" value={f.recruiter_name} onChange={set("recruiter_name")} /></div>
        <div><Label htmlFor="re">Email</Label><Input id="re" type="email" value={f.recruiter_email} onChange={set("recruiter_email")} /></div>
        <div><Label htmlFor="rl">LinkedIn URL</Label><Input id="rl" type="url" value={f.recruiter_linkedin} onChange={set("recruiter_linkedin")} /></div>
      </fieldset>
      <div><Label htmlFor="no">Notes</Label><Textarea id="no" value={f.notes} onChange={set("notes")} /></div>
      <div><Label htmlFor="if">Interview feedback</Label><Textarea id="if" value={f.interview_feedback} onChange={set("interview_feedback")} /></div>
      <Button>Save</Button>
    </form>
  );
}

export default function ApplicationPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const { data: app, error, mutate } = useSWR<AppDetail>(`/applications/${id}`, fetcher);
  const [note, setNote] = useState("");
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  if (error) return <p className="text-sm text-danger" role="alert">{(error as Error).message}</p>;
  if (!app) return <p className="text-sm text-muted">Loading…</p>;
  app.stages.forEach((s) => { STAGE_NAME[s.value] = s.label; });

  async function act(fn: () => Promise<unknown>, ok: string) {
    setMsg(null);
    try { await fn(); await mutate(); setMsg({ ok: true, text: ok }); } catch (e) { setMsg({ ok: false, text: (e as Error).message }); }
  }

  return (
    <>
      <Link href="/applications" className="mb-3 inline-flex items-center gap-1 text-sm text-muted hover:text-foreground"><ArrowLeft className="size-4" aria-hidden />Board</Link>
      <PageHeader title={app.job_title} description={app.company_name} actions={
        <div className="flex flex-wrap items-center gap-2">
          <label><span className="sr-only">Stage</span>
            <select value={app.stage} onChange={(e) => act(() => send(`/applications/${id}/move`, "POST", { stage: e.target.value as Stage }), "Stage updated")}
              className="h-10 max-w-full min-w-0 rounded-lg border border-border bg-surface px-3 text-sm">
              {app.stages.map((s) => <option key={s.value} value={s.value}>{s.label}</option>)}
            </select></label>
          <Button variant="ghost" onClick={async () => {
            if (!window.confirm("Delete this card, its history and its drafts?")) return;
            await send(`/applications/${id}`, "DELETE"); router.push("/applications");
          }}><Trash2 className="size-4" aria-hidden />Delete</Button>
        </div>} />
      {msg && <p className={msg.ok ? "mb-3 text-sm text-primary" : "mb-3 text-sm text-danger"} role={msg.ok ? "status" : "alert"}>{msg.text}</p>}
      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_340px]">
        <div className="space-y-5">
          <Card>
            <CardHeader><CardTitle>Details</CardTitle>
              <div className="flex flex-wrap gap-2 text-sm">
                {app.job_id && <Link className="text-primary underline" href={`/jobs/${app.job_id}`}>Job in GreenHire</Link>}
                {app.job_url && <a className="inline-flex items-center gap-1 text-primary underline" href={app.job_url} target="_blank" rel="noopener noreferrer">Posting<ExternalLink className="size-3" aria-hidden /></a>}
              </div>
            </CardHeader>
            <CardContent><Details app={app} save={(b) => act(() => send(`/applications/${id}`, "PATCH", b), "Saved")} /></CardContent>
          </Card>
          <Card>
            <CardHeader><CardTitle>Drafts for this application</CardTitle></CardHeader>
            <CardContent className="space-y-4">
              <DraftButtons jobId={app.job_id} applicationId={app.id} />
              {app.documents.length > 0 && (
                <ul className="divide-y divide-border text-sm">
                  {app.documents.map((d) => (
                    <li key={d.id} className="flex items-center justify-between gap-2 py-2">
                      <Link href={`/toolkit/drafts/${d.id}`} className="min-w-0 truncate hover:text-primary">{d.title}</Link>
                      <span className="flex shrink-0 gap-1">{d.edited && <Badge>Edited</Badge>}<Badge tone={d.generated_by === "claude" ? "info" : "neutral"}>{d.generated_by === "claude" ? "Claude" : "Rules"}</Badge></span>
                    </li>
                  ))}
                </ul>
              )}
            </CardContent>
          </Card>
        </div>
        <div className="space-y-5">
          {app.published_contacts.length > 0 && (
            <Card>
              <CardHeader><CardTitle>Contacts the employer published</CardTitle></CardHeader>
              <CardContent className="space-y-3 text-sm">
                {app.published_contacts.map((c) => (
                  <div key={c.id}>
                    <p className="font-medium">{c.name}</p>
                    {c.designation && <p className="text-xs text-muted">{c.designation}</p>}
                    {c.work_email && <p className="break-all">{c.work_email}</p>}
                    <p className="text-xs"><a className="text-primary underline" href={c.source_url} target="_blank" rel="noopener noreferrer">Where it was published</a></p>
                    <Button size="sm" variant="secondary" className="mt-1" onClick={() => act(() => send(`/applications/${id}`, "PATCH", {
                      recruiter_name: c.name.endsWith("inbox") ? null : c.name, recruiter_email: c.work_email, recruiter_linkedin: c.linkedin_url,
                    }), "Contact copied to this card")}>Use on this card</Button>
                  </div>
                ))}
              </CardContent>
            </Card>
          )}
          <Card>
            <CardHeader><CardTitle>History</CardTitle></CardHeader>
            <CardContent className="space-y-3">
              <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); if (note.trim()) act(() => send(`/applications/${id}/notes`, "POST", { text: note }).then(() => setNote("")), "Note added"); }}>
                <Input aria-label="Add a note" placeholder="Add a note" value={note} onChange={(e) => setNote(e.target.value)} />
                <Button variant="secondary">Add</Button>
              </form>
              <ol className="space-y-2.5 text-sm">
                {app.events.map((e) => (
                  <li key={e.id} className="border-l-2 border-border pl-3">
                    <p>{eventText(e)}</p>
                    <p className="text-xs text-muted">{new Date(e.created_at).toLocaleString()}</p>
                  </li>
                ))}
              </ol>
            </CardContent>
          </Card>
        </div>
      </div>
    </>
  );
}
