"use client";
import Link from "next/link";
import useSWR from "swr";
import { useState } from "react";
import { CheckCircle2, Info, TriangleAlert } from "lucide-react";
import { ApiError, fetcher } from "@/lib/api";
import type { ATSCheck, CVAnalysis, Check } from "@/lib/types";
import { PageHeader } from "@/components/page-header";
import { JobPicker } from "@/components/toolkit/job-picker";
import { ToolkitTabs } from "@/components/toolkit/toolkit-tabs";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

const ICON = { ok: CheckCircle2, warn: TriangleAlert, info: Info };
const COLOR = { ok: "text-primary", warn: "text-warning", info: "text-info" };

function Checks({ checks }: { checks: Check[] }) {
  return (
    <ul className="space-y-2.5">
      {checks.map((c) => {
        const I = ICON[c.status];
        return (
          <li key={c.item} className="flex gap-2.5 text-sm">
            <I className={`mt-0.5 size-4 shrink-0 ${COLOR[c.status]}`} aria-label={c.status === "ok" ? "Fine" : c.status === "warn" ? "Needs work" : "Note"} />
            <div><p className="font-medium">{c.item}</p>{c.detail && <p className="text-muted">{c.detail}</p>}</div>
          </li>
        );
      })}
    </ul>
  );
}

function Analysis() {
  const { data, error } = useSWR<CVAnalysis>("/toolkit/cv-analysis", fetcher, { shouldRetryOnError: false });
  return (
    <Card>
      <CardHeader><CardTitle>CV analyser</CardTitle>{data && <Badge>{data.passed} of {data.total} fine</Badge>}</CardHeader>
      <CardContent className="space-y-3">
        {error instanceof ApiError && error.status === 404 && <p className="text-sm text-muted">Create a profile first. <Link className="underline" href="/toolkit">Upload a CV</Link> or add the demo profile.</p>}
        {!data && !error && <p className="text-sm text-muted">Checking…</p>}
        {data && <><p className="text-xs text-muted">{data.note}</p><Checks checks={data.checks} /></>}
      </CardContent>
    </Card>
  );
}

function Ats() {
  const [jobId, setJobId] = useState("");
  const { data, error } = useSWR<ATSCheck>(jobId ? `/toolkit/ats-check?job_id=${jobId}` : null, fetcher, { shouldRetryOnError: false });
  return (
    <Card>
      <CardHeader><CardTitle>ATS keyword check</CardTitle>{data?.coverage != null && <Badge tone={data.coverage >= 60 ? "success" : "warning"}>{data.found} of {data.total} keywords</Badge>}</CardHeader>
      <CardContent className="space-y-4">
        <JobPicker value={jobId} onChange={setJobId} />
        {error && <p className="text-sm text-danger" role="alert">{(error as Error).message}</p>}
        {jobId && !data && !error && <p className="text-sm text-muted">Checking…</p>}
        {data && (
          <>
            <p className="text-xs text-muted">{data.note} {data.cv_id ? "Checked against your latest parsed CV file." : "Checked against your profile (no parsed CV file is linked to it)."}</p>
            {data.keywords.length > 0 && (
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead><tr className="text-left text-xs text-muted"><th className="py-1 pr-3 font-medium">Keyword in the posting</th><th className="py-1 pr-3 font-medium">Profile</th>{data.cv_id && <th className="py-1 font-medium">CV file</th>}</tr></thead>
                  <tbody>{data.keywords.map((k) => (
                    <tr key={k.keyword} className="border-t border-border">
                      <td className="py-1.5 pr-3">{k.keyword}</td>
                      <td className="py-1.5 pr-3">{k.in_profile ? <Badge tone="success">Yes</Badge> : <Badge>No</Badge>}</td>
                      {data.cv_id && <td className="py-1.5">{k.in_cv ? <Badge tone="success">Yes</Badge> : <Badge>No</Badge>}</td>}
                    </tr>))}</tbody>
                </table>
              </div>
            )}
            {data.tips.length > 0 && <ul className="list-disc space-y-1 pl-5 text-sm">{data.tips.map((t) => <li key={t}>{t}</li>)}</ul>}
          </>
        )}
      </CardContent>
    </Card>
  );
}

export default function CvCheckPage() {
  return (
    <>
      <PageHeader title="CV & Career Toolkit" description="Check your CV and see how well it covers the keywords in a job you are tracking." />
      <ToolkitTabs />
      <div className="grid gap-5 lg:grid-cols-2"><Analysis /><Ats /></div>
    </>
  );
}
