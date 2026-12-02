"use client";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import useSWR from "swr";
import { Suspense, useState } from "react";
import { fetcher } from "@/lib/api";
import type { DocSummary, JobDetail } from "@/lib/types";
import { PageHeader } from "@/components/page-header";
import { DraftButtons } from "@/components/toolkit/draft-buttons";
import { JobPicker } from "@/components/toolkit/job-picker";
import { ToolkitTabs } from "@/components/toolkit/toolkit-tabs";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

function NewDraft() {
  const q = useSearchParams().get("job") ?? "";
  const [jobId, setJobId] = useState(q);
  const { data: job } = useSWR<JobDetail>(q ? `/jobs/${q}` : null, fetcher);
  return (
    <Card>
      <CardHeader><CardTitle>New draft</CardTitle></CardHeader>
      <CardContent className="space-y-4">
        <JobPicker value={jobId} onChange={setJobId} extra={job ? { id: job.id, label: `${job.title}, ${job.company}` } : null} />
        {jobId && <DraftButtons jobId={jobId} />}
      </CardContent>
    </Card>
  );
}

function DraftList() {
  const { data } = useSWR<{ items: DocSummary[] }>("/documents", fetcher);
  if (!data) return <p className="text-sm text-muted">Loading drafts…</p>;
  if (!data.items.length) return <Card className="p-5 text-sm text-muted">No drafts yet.</Card>;
  return (
    <Card>
      <ul className="divide-y divide-border">
        {data.items.map((d) => (
          <li key={d.id} className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 text-sm">
            <div className="min-w-0">
              <Link href={`/toolkit/drafts/${d.id}`} className="font-medium hover:text-primary">{d.title}</Link>
              <p className="text-xs text-muted">{new Date(d.updated_at).toLocaleString()}</p>
            </div>
            <span className="flex gap-1">
              {d.meta?.edited && <Badge>Edited</Badge>}
              <Badge tone={d.generated_by === "claude" ? "info" : "neutral"}>{d.generated_by === "claude" ? "Polished by Claude" : "Rules"}</Badge>
            </span>
          </li>
        ))}
      </ul>
    </Card>
  );
}

export default function DraftsPage() {
  return (
    <>
      <PageHeader title="CV & Career Toolkit" description="Tailored CVs, cover letters, recruiter emails, LinkedIn notes and interview prep for a job you are tracking. You edit them, download them and send them yourself." />
      <ToolkitTabs />
      <div className="space-y-5">
        <Suspense fallback={null}><NewDraft /></Suspense>
        <h2 className="text-sm font-semibold">Your drafts</h2>
        <DraftList />
      </div>
    </>
  );
}
