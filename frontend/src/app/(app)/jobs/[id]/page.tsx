"use client";
import Link from "next/link";
import useSWR, { useSWRConfig } from "swr";
import { useParams } from "next/navigation";
import { useState } from "react";
import { ArrowLeft, ExternalLink, RefreshCw } from "lucide-react";
import { ApiError, fetcher, send } from "@/lib/api";
import { ARRANGEMENT_LABEL, CATEGORY_LABEL, EMPLOYMENT_LABEL, INDIA_LABEL, STATUS_LABEL } from "@/lib/labels";
import type { AppCard, AppDetail, JobDetail, JobFit, JobMatch } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { Badge, type Tone } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

const INDIA_TONE: Record<string, Tone> = { yes: "success", no: "neutral", unclear: "warning" };
const FIT_TONE: Record<string, Tone> = { ok: "success", warn: "warning", info: "neutral" };

function Fact({ label, value }: { label: string; value: React.ReactNode }) {
  return <div><dt className="text-xs text-muted">{label}</dt><dd className="text-sm">{value}</dd></div>;
}

function Description({ text: raw }: { text: string }) {
  // List items that wrapped a <p> arrive as "-" on its own line followed by the text; join them back up.
  const text = raw.replace(/^[ \t]*-[ \t]*\n+(?=\S)/gm, "- ").replace(/\n{2,}(?=- )/g, "\n");
  return (
    <div className="space-y-2 text-sm leading-relaxed">
      {text.split(/\n{2,}/).map((para, i) => {
        const lines = para.split("\n").filter((l) => l.trim());
        if (lines.length && lines.every((l) => l.trimStart().startsWith("- "))) {
          return <ul key={i} className="list-disc space-y-1 pl-5">{lines.map((l, j) => <li key={j}>{l.trimStart().slice(2)}</li>)}</ul>;
        }
        return <p key={i} className="whitespace-pre-line">{para}</p>;
      })}
    </div>
  );
}

function MatchCard({ jobId }: { jobId: string }) {
  const { data, error } = useSWR<JobMatch>(`/jobs/${jobId}/match`, fetcher, { shouldRetryOnError: false });
  if (error instanceof ApiError && error.status === 404) return null; // the fit card already asks for a profile
  return (
    <Card>
      <CardHeader><CardTitle>Match score</CardTitle></CardHeader>
      <CardContent className="space-y-3 text-sm">
        {error && <p className="text-danger">{(error as Error).message}</p>}
        {!data && !error && <p className="text-muted">Scoring…</p>}
        {data && (
          <>
            <div className="flex items-baseline gap-2">
              <span className="text-3xl font-semibold tabular-nums">{data.overall_score ?? "–"}</span>
              <span className="text-muted">/ 100 for {data.profile.label}</span>
            </div>
            {data.overall_score == null
              ? <p className="text-xs text-muted">{data.explanation} Parts the posting or your profile don&apos;t cover are left out, not guessed.</p>
              : data.coverage < 100 && <p className="text-xs text-muted">Scored on {data.coverage}% of your weights. Parts the posting or your profile don&apos;t cover are left out, not guessed.</p>}
            <ul className="space-y-2.5">
              {Object.entries(data.components).map(([k, c]) => (
                <li key={k}>
                  <div className="flex justify-between text-xs"><span className="font-medium">{c.label} <span className="text-muted">({c.weight}%)</span></span>
                    <span className="tabular-nums">{c.assessed ? c.score : "not scored"}</span></div>
                  <div className="mt-1 h-1.5 rounded-full bg-surface-2" aria-hidden>
                    {c.assessed && <div className="h-1.5 rounded-full bg-primary" style={{ width: `${c.score}%` }} />}
                  </div>
                  <p className="mt-0.5 text-xs text-muted">{c.detail}</p>
                </li>
              ))}
            </ul>
            {data.recommendations.length > 0 && <ul className="list-disc space-y-1 pl-4 text-xs text-muted">{data.recommendations.map((r) => <li key={r}>{r}</li>)}</ul>}
            <p className="text-xs text-muted">Change the weights in <Link className="underline" href="/settings">Settings</Link>.</p>
          </>
        )}
      </CardContent>
    </Card>
  );
}

function VerifyCard({ job, onChecked }: { job: JobDetail; onChecked: () => void }) {
  const { mutate } = useSWRConfig();
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const last = job.verifications[0];
  async function check() {
    setBusy(true); setErr("");
    try { await send(`/jobs/${job.id}/verify`, "POST"); onChecked(); mutate(`/agents/job-fit/${job.id}`); }
    catch (e) { setErr((e as Error).message); }
    finally { setBusy(false); }
  }
  const flags = last?.suspicious_flags ?? [];
  return (
    <Card>
      <CardHeader><CardTitle>Is it still open?</CardTitle></CardHeader>
      <CardContent className="space-y-3 text-sm">
        <div className="flex items-center gap-2">
          <Badge tone={job.verification_status === "verified_open" ? "success" : ["expired", "removed"].includes(job.verification_status) ? "danger" : "warning"}>
            {STATUS_LABEL[job.verification_status] ?? job.verification_status}</Badge>
          {last && <span className="text-xs text-muted">checked {new Date(last.checked_at).toLocaleString()}</span>}
        </div>
        {last ? (
          <div className="text-xs">
            <p>{last.reason ?? "No reason recorded."}</p>
            {last.snippet && <p className="mt-1 italic text-muted">&ldquo;{last.snippet}&rdquo;</p>}
            {last.deadline && <p className="mt-1 text-muted">{last.deadline}</p>}
            {last.error && <p className="mt-1 text-muted">{last.error}</p>}
          </div>
        ) : <p className="text-xs text-muted">Not checked yet.</p>}
        {flags.length > 0 && (
          <div role="alert" className="rounded-lg bg-danger-soft p-2 text-xs text-danger">
            <p className="font-medium">Be careful with this listing</p>
            <ul className="mt-1 list-disc pl-4">{flags.map((f) => <li key={f}>{f}</li>)}</ul>
          </div>
        )}
        <Button size="sm" variant="secondary" disabled={busy} onClick={check}><RefreshCw className={`size-4 ${busy ? "animate-spin" : ""}`} />{busy ? "Checking…" : "Check now"}</Button>
        {err && <p className="text-xs text-danger">{err}</p>}
        {job.verifications.length > 1 && (
          <details className="text-xs text-muted"><summary className="cursor-pointer">Earlier checks</summary>
            <ul className="mt-1 space-y-0.5">{job.verifications.slice(1).map((v) => (
              <li key={v.checked_at}>{v.checked_at.slice(0, 10)}: {STATUS_LABEL[v.result_status] ?? v.result_status}. {v.reason}</li>
            ))}</ul></details>
        )}
      </CardContent>
    </Card>
  );
}

function FitCard({ jobId }: { jobId: string }) {
  const { data, error } = useSWR<JobFit>(`/agents/job-fit/${jobId}`, fetcher, { shouldRetryOnError: false });
  return (
    <Card>
      <CardHeader><CardTitle>Fit check</CardTitle></CardHeader>
      <CardContent className="space-y-3 text-sm">
        {error instanceof ApiError && error.status === 404 && (
          <p className="text-muted">Create a profile to see how you match. <Link className="underline" href="/toolkit">Upload a CV</Link> or add the demo profile.</p>
        )}
        {error && !(error instanceof ApiError && error.status === 404) && <p className="text-danger">{(error as Error).message}</p>}
        {!data && !error && <p className="text-muted">Checking…</p>}
        {data && (
          <>
            <p className="text-muted">{data.note}</p>
            {data.matched_skills.length > 0 && (
              <div><p className="mb-1 text-xs font-medium text-muted">You have</p>
                <div className="flex flex-wrap gap-1.5">{data.matched_skills.map((s) => <Badge key={s} tone="success">{s}</Badge>)}</div></div>
            )}
            {data.missing_skills.length > 0 && (
              <div><p className="mb-1 text-xs font-medium text-muted">Not on your profile</p>
                <div className="flex flex-wrap gap-1.5">{data.missing_skills.map((s) => <Badge key={s} tone="warning">{s}</Badge>)}</div></div>
            )}
            <ul className="space-y-2">
              {data.checklist.map((c) => (
                <li key={c.item} className="flex items-start gap-2">
                  <Badge tone={FIT_TONE[c.status]}>{c.status === "ok" ? "OK" : c.status === "warn" ? "Check" : "Note"}</Badge>
                  <span><span className="font-medium">{c.item}.</span> <span className="text-muted">{c.detail}</span></span>
                </li>
              ))}
            </ul>
          </>
        )}
      </CardContent>
    </Card>
  );
}

function TrackCard({ jobId }: { jobId: string }) {
  const { data, mutate } = useSWR<{ application: AppCard | null }>(`/applications/by-job/${jobId}`, fetcher);
  const [err, setErr] = useState<string | null>(null);
  const app = data?.application;
  return (
    <Card>
      <CardHeader><CardTitle>My application</CardTitle>{app && <Badge tone="info">{app.stage_label}</Badge>}</CardHeader>
      <CardContent className="space-y-2 text-sm">
        {data && !app && (
          <Button size="sm" onClick={async () => {
            setErr(null);
            try { const a = await send<AppDetail>("/applications", "POST", { job_id: jobId }); mutate({ application: a }, { revalidate: false }); }
            catch (e) { setErr((e as Error).message); }
          }}>Track this job</Button>
        )}
        {app && <p><Link className="text-primary underline" href={`/applications/${app.id}`}>Open on your board</Link>, add notes, or draft a cover letter.</p>}
        {!app && <p className="text-muted"><Link className="text-primary underline" href={`/toolkit/drafts?job=${jobId}`}>Draft a CV or cover letter</Link> without tracking it.</p>}
        {err && <p className="text-danger" role="alert">{err}</p>}
      </CardContent>
    </Card>
  );
}

export default function JobDetailPage() {
  const { id } = useParams<{ id: string }>();
  const { data: job, error, mutate } = useSWR<JobDetail>(`/jobs/${id}`, fetcher, { shouldRetryOnError: false });

  if (error) {
    return (
      <Card className="p-6 text-sm" role="alert">
        {error instanceof ApiError && error.status === 404 ? "This job is not in GreenHire, or it has been removed." : (error as Error).message}{" "}
        <Link className="underline" href="/jobs">Back to jobs</Link>
      </Card>
    );
  }
  if (!job) return <p className="text-sm text-muted">Loading job…</p>;

  const src = job.source;
  // Remote OK's terms ask for a followed link back to them, so that one link is not marked nofollow.
  const sourceRel = src?.follow_link ? "noopener noreferrer" : "noopener noreferrer nofollow";
  const evidence = Object.entries(job.category_evidence);

  return (
    <div className="space-y-6">
      <Link href="/jobs" className="inline-flex items-center gap-1 text-sm text-muted hover:text-foreground"><ArrowLeft className="size-4" />All jobs</Link>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0">
          <h1 className="text-xl font-semibold tracking-tight">{job.title}</h1>
          <p className="mt-1 text-sm text-muted">{job.company} · {job.location}</p>
          <div className="mt-2 flex flex-wrap gap-1.5">
            <Badge tone={INDIA_TONE[job.india_eligible]}>{INDIA_LABEL[job.india_eligible]}</Badge>
            <Badge>{ARRANGEMENT_LABEL[job.work_arrangement] ?? job.work_arrangement}</Badge>
            {job.categories.map((c) => <Badge key={c} tone="info">{CATEGORY_LABEL[c] ?? c}</Badge>)}
            {job.verification_status !== "open_unverified" && <Badge tone={job.verification_status === "verified_open" ? "success" : "warning"}>{STATUS_LABEL[job.verification_status]}</Badge>}
          </div>
        </div>
        <div className="flex flex-col items-end gap-1.5">
          <a href={job.url} target="_blank" rel="noopener noreferrer nofollow"
            className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-primary px-4 text-sm font-medium text-primary-foreground hover:opacity-90">
            Apply on original site<ExternalLink className="size-4" />
          </a>
          <p className="text-xs text-muted">Opens the employer or source page. GreenHire never applies for you.</p>
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-[1fr_320px]">
        <div className="space-y-6">
          <Card>
            <CardContent className="grid grid-cols-2 gap-4 pt-5 sm:grid-cols-3">
              <Fact label="Salary" value={job.salary} />
              <Fact label="Employment" value={EMPLOYMENT_LABEL[job.employment_type] ?? job.employment_type} />
              <Fact label="Experience" value={job.experience_min_years != null ? `${job.experience_min_years}+ years` : ["not_stated", "unknown", ""].includes(job.experience_level) ? "Not stated" : job.experience_level} />
              <Fact label="Posted" value={job.posted_at} />
              <Fact label="Deadline" value={job.deadline} />
              <Fact label="Found by GreenHire" value={job.discovered_at?.slice(0, 10) ?? "Not stated"} />
            </CardContent>
          </Card>
          <Card>
            <CardHeader><CardTitle>Job description</CardTitle></CardHeader>
            <CardContent>
              {job.description ? <Description text={job.description} /> : <p className="text-sm text-muted">The source did not include a description. Read it on the original page.</p>}
            </CardContent>
          </Card>
        </div>

        <div className="space-y-6">
          <TrackCard jobId={job.id} />
          <MatchCard jobId={job.id} />
          <VerifyCard job={job} onChecked={() => mutate()} />
          <FitCard jobId={job.id} />
          <Card>
            <CardHeader><CardTitle>Why these labels</CardTitle></CardHeader>
            <CardContent className="space-y-3 text-sm">
              <div>
                <p className="text-xs font-medium text-muted">Open to India: {INDIA_LABEL[job.india_eligible]}</p>
                <p className="mt-0.5">{job.eligibility_evidence ?? "The posting does not say who can apply, so this is marked unclear."}</p>
                {job.eligible_countries.length > 0 && <p className="mt-0.5 text-xs text-muted">Countries named: {job.eligible_countries.join(", ")}</p>}
              </div>
              {evidence.length > 0 && (
                <div>
                  <p className="text-xs font-medium text-muted">Sectors, from these phrases</p>
                  <ul className="mt-1 space-y-1">
                    {evidence.map(([cat, words]) => (
                      <li key={cat}><span className="font-medium">{CATEGORY_LABEL[cat] ?? cat}:</span> <span className="text-muted">{words.join(", ")}</span></li>
                    ))}
                  </ul>
                </div>
              )}
            </CardContent>
          </Card>
          <Card>
            <CardHeader><CardTitle>Source</CardTitle></CardHeader>
            <CardContent className="space-y-2 text-sm">
              <p>
                Listed on{" "}
                {src?.homepage_url
                  ? <a className="text-primary underline" href={src.homepage_url} target="_blank" rel={sourceRel}>{src.name}</a>
                  : src?.name ?? "an unknown source"}
                {job.source_url && <> · <a className="text-primary underline" href={job.source_url} target="_blank" rel={sourceRel}>view listing</a></>}
              </p>
              {job.also_listed_on.length > 0 && (
                <div><p className="text-xs font-medium text-muted">Also listed on</p>
                  <ul className="mt-1 space-y-0.5">{job.also_listed_on.map((d) => (
                    <li key={d.url}><a className="text-primary underline" href={d.url} target="_blank" rel="noopener noreferrer nofollow">{d.source}</a></li>
                  ))}</ul></div>
              )}
              {job.terms_notes && <p className="text-xs text-muted">{job.terms_notes}</p>}
              {job.last_checked_at && <p className="text-xs text-muted">Last checked {job.last_checked_at.slice(0, 10)}</p>}
              {job.history.length > 0 && (
                <div><p className="text-xs font-medium text-muted">Changes</p>
                  <ul className="mt-1 space-y-0.5 text-xs text-muted">{job.history.map((h, i) => (
                    <li key={i}>{h.changed_at.slice(0, 10)}: {h.type}{h.fields.length ? ` (${h.fields.join(", ")})` : ""}</li>
                  ))}</ul></div>
              )}
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}
