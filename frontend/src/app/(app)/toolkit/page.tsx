"use client";
import Link from "next/link";
import useSWR from "swr";
import { useRef, useState } from "react";
import { FileText, RefreshCw, Trash2, Upload } from "lucide-react";
import { api, fetcher, send } from "@/lib/api";
import { useUser } from "@/lib/auth";
import type { CV, CVDetail, Profile } from "@/lib/types";
import { PageHeader } from "@/components/page-header";
import { ToolkitTabs } from "@/components/toolkit/toolkit-tabs";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

const ACCEPT = ".pdf,.docx,.txt,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document,text/plain";

function kb(n: number) { return n < 1024 * 1024 ? `${Math.round(n / 1024)} KB` : `${(n / 1024 / 1024).toFixed(1)} MB`; }

function StatusBadge({ cv }: { cv: CV }) {
  if (cv.parse_status === "parsed") return <Badge tone="success">Parsed{cv.parse_method === "claude" ? " with Claude" : " with rules"}</Badge>;
  if (cv.parse_status === "failed") return <Badge tone="danger">Parse failed</Badge>;
  return <Badge>Pending</Badge>;
}

function List({ title, items }: { title: string; items?: string[] }) {
  if (!items?.length) return null;
  return (
    <div><h4 className="mb-1.5 text-xs font-medium uppercase tracking-wide text-muted">{title}</h4>
      <div className="flex flex-wrap gap-1.5">{items.map((i) => <Badge key={i}>{i}</Badge>)}</div></div>
  );
}

function CVReview({ id, profiles, onChanged }: { id: string; profiles: Profile[]; onChanged: () => void }) {
  const { data: cv, mutate } = useSWR<CVDetail>(`/cvs/${id}`, fetcher);
  const [target, setTarget] = useState<string>("new");
  const [overwrite, setOverwrite] = useState(false);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: React.ReactNode } | null>(null);
  if (!cv) return <Card className="p-5 text-sm text-muted">Loading CV…</Card>;
  const d = cv.parsed_data ?? {};

  async function run<T>(fn: () => Promise<T>, ok: (r: T) => React.ReactNode) {
    setBusy(true); setMsg(null);
    try { const r = await fn(); setMsg({ ok: true, text: ok(r) }); }
    catch (e) { setMsg({ ok: false, text: (e as Error).message }); }
    finally { setBusy(false); }
  }

  return (
    <Card>
      <CardHeader className="flex flex-row flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <CardTitle className="truncate">{cv.original_filename}</CardTitle>
          <p className="mt-1 text-xs text-muted">{kb(cv.size_bytes)} · uploaded {new Date(cv.created_at).toLocaleString()}</p>
        </div>
        <StatusBadge cv={cv} />
      </CardHeader>
      <CardContent className="space-y-5">
        {cv.parse_status === "failed" && <p className="text-sm text-danger">{cv.parse_error}</p>}
        {!!d.warnings?.length && (
          <ul className="list-disc space-y-1 rounded-lg bg-warning-soft py-3 pl-8 pr-4 text-sm text-warning">{d.warnings.map((w) => <li key={w}>{w}</li>)}</ul>
        )}
        {cv.parse_status === "parsed" && (
          <>
            <dl className="grid gap-3 text-sm sm:grid-cols-2">
              <div><dt className="text-muted">Name found</dt><dd className="font-medium">{d.full_name ?? "Not found"}</dd></div>
              <div><dt className="text-muted">Years of experience (from dated roles)</dt><dd className="font-medium">{d.years_experience ?? "Not found"}</dd></div>
            </dl>
            {!!d.skills?.length && (
              <div>
                <h4 className="mb-1.5 text-xs font-medium uppercase tracking-wide text-muted">Skills found ({d.skills.length})</h4>
                <div className="flex flex-wrap gap-1.5">
                  {d.skills.map((s) => <Badge key={s.name} tone="success" title={`Evidence: ${s.evidence}`}>{s.name}</Badge>)}
                </div>
                <p className="mt-1.5 text-xs text-muted">Every skill is backed by text in your CV. Hover a skill to see the line it came from.</p>
              </div>
            )}
            <List title="Tools" items={d.tools} />
            <List title="Mentioned only as interests (not counted as skills)" items={d.interest_terms} />
            {!!d.experience?.length && (
              <div><h4 className="mb-1.5 text-xs font-medium uppercase tracking-wide text-muted">Experience</h4>
                <ul className="space-y-1 text-sm">{d.experience.map((e, i) => (
                  <li key={i}><span className="font-medium">{e.title ?? "Role"}</span>{e.organization && <> at {e.organization}</>}
                    <span className="text-muted"> · {e.start ?? "?"} to {e.current ? "present" : e.end ?? "?"}</span></li>))}</ul></div>
            )}
            {!!d.education?.length && (
              <div><h4 className="mb-1.5 text-xs font-medium uppercase tracking-wide text-muted">Education</h4>
                <ul className="space-y-1 text-sm">{d.education.map((e, i) => (
                  <li key={i}>{e.degree}{e.institution && <span className="text-muted">, {e.institution}</span>}
                    {e.status === "in_progress" && <Badge className="ml-2" tone="info">In progress</Badge>}</li>))}</ul></div>
            )}
            <div className="space-y-3 rounded-lg border border-border p-4">
              <h4 className="text-sm font-medium">Use this CV for a profile</h4>
              <div className="flex flex-wrap items-center gap-3">
                <select aria-label="Target profile" value={target} onChange={(e) => setTarget(e.target.value)}
                  className="h-9 rounded-lg border border-border bg-surface px-2 text-sm">
                  <option value="new">Create a new profile</option>
                  {profiles.map((p) => <option key={p.id} value={p.id}>Update: {p.label}</option>)}
                </select>
                {target !== "new" && (
                  <label className="flex items-center gap-2 text-sm"><input type="checkbox" className="size-4 accent-[var(--primary)]" checked={overwrite} onChange={(e) => setOverwrite(e.target.checked)} />
                    Replace fields I already filled in</label>
                )}
                <Button size="sm" disabled={busy} onClick={() => run(
                  () => send<Profile>(`/cvs/${cv.id}/apply`, "POST", { profile_id: target === "new" ? null : target, overwrite }),
                  (p) => { onChanged(); return <>Applied to <Link className="underline" href={`/toolkit/profiles/${p.id}`}>{p.label}</Link>. Review it there.</>; })}>
                  Apply to profile
                </Button>
              </div>
              <p className="text-xs text-muted">Without the replace option, only empty fields are filled and skills are added, so your edits are kept.</p>
            </div>
          </>
        )}
        {cv.text_preview && (
          <details className="text-sm"><summary className="cursor-pointer text-muted">Show extracted text</summary>
            <pre className="mt-2 max-h-72 overflow-auto whitespace-pre-wrap rounded-lg bg-surface-2 p-3 text-xs">{cv.text_preview}</pre></details>
        )}
        <div className="flex flex-wrap items-center gap-3 border-t border-border pt-4">
          <Button size="sm" variant="secondary" disabled={busy} onClick={() => run(
            async () => { const r = await send<CVDetail>(`/cvs/${cv.id}/reparse`, "POST"); await mutate(r, false); onChanged(); return r; },
            () => "Parsed again")}><RefreshCw className="size-4" />Parse again</Button>
          <Button size="sm" variant="danger" disabled={busy} onClick={() => {
            if (!window.confirm(`Delete ${cv.original_filename}? The file is removed from the server.`)) return;
            run(async () => { await api(`/cvs/${cv.id}`, { method: "DELETE" }); onChanged(); }, () => "Deleted");
          }}><Trash2 className="size-4" />Delete CV</Button>
          {msg && <span role="status" className={msg.ok ? "text-sm text-primary" : "text-sm text-danger"}>{msg.text}</span>}
        </div>
      </CardContent>
    </Card>
  );
}

export default function ToolkitPage() {
  const { user } = useUser();
  const { data: cvs, mutate } = useSWR<CV[]>("/cvs", fetcher);
  const { data: profiles, mutate: mutateProfiles } = useSWR<Profile[]>("/profiles", fetcher);
  const [selected, setSelected] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const current = selected && cvs?.some((c) => c.id === selected) ? selected : cvs?.[0]?.id ?? null;

  async function upload(file: File) {
    setUploading(true); setError(null);
    const form = new FormData();
    form.append("file", file);
    try {
      const cv = await api<CVDetail>("/cvs", { method: "POST", body: form });
      await mutate(); setSelected(cv.id);
    } catch (e) { setError((e as Error).message); }
    finally { setUploading(false); if (input.current) input.current.value = ""; }
  }

  return (
    <>
      <PageHeader title="CV & Career Toolkit" description="Upload your CV, check what GreenHire extracted, and turn it into a profile for matching." />
      <ToolkitTabs />
      <div className="mb-6 rounded-lg border border-border bg-surface p-4 text-sm">
        {user?.ai_processing_consent
          ? <>AI parsing is <span className="font-medium">on</span>. When the server has an Anthropic API key, your CV text is sent to Claude for parsing. Otherwise the on-server rules parser is used. <Link className="underline" href="/settings">Change in Settings</Link>.</>
          : <>AI parsing is <span className="font-medium">off</span>. Your CV is parsed on the server with rules only and is never sent to an outside AI service. <Link className="underline" href="/settings">Change in Settings</Link>.</>}
      </div>
      <div className="grid gap-6 lg:grid-cols-[280px_1fr]">
        <div className="space-y-3">
          <input ref={input} type="file" accept={ACCEPT} className="sr-only" id="cv-file" data-testid="cv-file"
            onChange={(e) => { const f = e.target.files?.[0]; if (f) upload(f); }} />
          <Button className="w-full" disabled={uploading} onClick={() => input.current?.click()}>
            <Upload className="size-4" />{uploading ? "Uploading and parsing…" : "Upload CV"}</Button>
          <p className="text-xs text-muted">PDF, DOCX or TXT, up to 10 MB. Files are stored privately and you can delete them any time.</p>
          {error && <p role="alert" className="text-sm text-danger">{error}</p>}
          {cvs?.length === 0 && <p className="text-sm text-muted">No CVs yet.</p>}
          <ul className="space-y-1.5">
            {cvs?.map((cv) => (
              <li key={cv.id}>
                <button onClick={() => setSelected(cv.id)} className={`flex w-full items-start gap-2 rounded-lg border p-3 text-left text-sm ${cv.id === current ? "border-primary bg-primary-soft" : "border-border hover:bg-surface-2"}`}>
                  <FileText className="mt-0.5 size-4 shrink-0 text-muted" />
                  <span className="min-w-0 flex-1"><span className="block truncate font-medium">{cv.original_filename}</span>
                    <span className="mt-1 block"><StatusBadge cv={cv} /></span></span>
                </button>
              </li>
            ))}
          </ul>
        </div>
        <div>
          {current ? <CVReview key={current} id={current} profiles={profiles ?? []} onChanged={() => { mutate(); mutateProfiles(); }} />
            : <Card className="p-8 text-center text-sm text-muted">Upload a CV to see what GreenHire finds in it. You can also <Link className="underline" href="/toolkit/profiles">build a profile by hand</Link>.</Card>}
        </div>
      </div>
    </>
  );
}
