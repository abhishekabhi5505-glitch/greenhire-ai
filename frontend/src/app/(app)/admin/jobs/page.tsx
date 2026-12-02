"use client";
import Link from "next/link";
import useSWR from "swr";
import { useState } from "react";
import { fetcher, send } from "@/lib/api";
import type { DupJob, Paged } from "@/lib/types";
import { Pager, when } from "@/components/admin/admin-tabs";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

const SIZE = 25;
const STEPS = [
  { key: "classify", label: "Re-tag sectors and skills", hint: "Runs the climate specialist over every job." },
  { key: "eligibility", label: "Re-check remote and India eligibility", hint: "Reads each posting's location rules again." },
  { key: "dedupe", label: "Link duplicates", hint: "Finds the same job posted on two sources. Jobs you unlinked are left alone." },
  { key: "verify", label: "Verify up to 100 jobs", hint: "Checks that postings are still live. Makes web requests, so it takes a few minutes." },
] as const;

function Side({ j, label, hidden }: { j: DupJob; label: string; hidden?: boolean }) {
  return (
    <div className="min-w-0 flex-1">
      <p className="text-xs text-muted">{label}</p>
      {hidden
        ? <a href={j.source_url} target="_blank" rel="noopener noreferrer" className="text-sm font-medium text-primary underline">{j.title}<span className="sr-only"> (opens the original posting)</span></a>
        : <Link href={`/jobs/${j.id}`} className="text-sm font-medium text-primary underline">{j.title}</Link>}
      <p className="text-xs text-muted">{j.company}{j.location ? ` · ${j.location}` : ""}</p>
      <p className="text-xs text-muted">{j.source ?? "Unknown source"} · found {when(j.discovered_at)}</p>
    </div>
  );
}

export default function AdminJobsPage() {
  const [steps, setSteps] = useState<string[]>(["classify", "eligibility", "dedupe"]);
  const [msg, setMsg] = useState<string | null>(null), [page, setPage] = useState(1);
  const { data, mutate } = useSWR<Paged<{ duplicate: DupJob; original: DupJob }>>(`/admin/duplicates?page=${page}&size=${SIZE}`, fetcher);

  async function reprocess() {
    setMsg(null);
    try {
      const r = await send<{ started: string[]; note: string }>("/admin/jobs/reprocess", "POST", { steps });
      setMsg(`Started: ${r.started.join(", ")}. ${r.note}`);
    } catch (e) { setMsg(e instanceof Error ? e.message : "Could not start"); }
  }
  async function unlink(id: string) {
    try { await send(`/admin/duplicates/${id}/unlink`, "POST"); mutate(); }
    catch (e) { setMsg(e instanceof Error ? e.message : "Could not unlink"); }
  }

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader><CardTitle>Reprocess jobs</CardTitle></CardHeader>
        <CardContent className="space-y-3 text-sm">
          <p className="text-muted">Use this after changing tagging rules or when listings look wrong. Each step is logged under Agent runs.</p>
          <fieldset className="space-y-2">
            <legend className="sr-only">Steps to run</legend>
            {STEPS.map((s) => (
              <label key={s.key} className="flex items-start gap-2">
                <input type="checkbox" className="mt-1 size-4" checked={steps.includes(s.key)}
                  onChange={(e) => setSteps(e.target.checked ? [...steps, s.key] : steps.filter((x) => x !== s.key))} />
                <span><span className="font-medium">{s.label}</span><span className="block text-xs text-muted">{s.hint}</span></span>
              </label>
            ))}
          </fieldset>
          <Button size="sm" disabled={!steps.length} onClick={reprocess}>Start</Button>
          {msg && <p aria-live="polite">{msg}</p>}
        </CardContent>
      </Card>

      <section aria-labelledby="dups">
        <div className="mb-2 flex flex-wrap items-baseline justify-between gap-2">
          <h2 id="dups" className="text-base font-semibold">Linked duplicates</h2>
          <p className="text-sm text-muted">{data ? `${data.total} linked` : "Loading…"}</p>
        </div>
        <p className="mb-3 text-sm text-muted">A duplicate is hidden from job lists and its original is shown instead. If two jobs are really different, unlink them and GreenHire will not link them again.</p>
        {data && !data.items.length && <Card className="p-4 text-sm text-muted">No duplicates are linked right now.</Card>}
        <ul className="space-y-2">
          {data?.items.map(({ duplicate, original }) => (
            <li key={duplicate.id}>
              <Card className="flex flex-col gap-3 p-4 md:flex-row md:items-center">
                <Side j={duplicate} label="Hidden duplicate" hidden />
                <Side j={original} label="Shown original" />
                <Button size="sm" variant="secondary" onClick={() => unlink(duplicate.id)}>Not a duplicate</Button>
              </Card>
            </li>
          ))}
        </ul>
        {data && <Pager page={page} total={data.total} size={SIZE} onPage={setPage} />}
      </section>
    </div>
  );
}
