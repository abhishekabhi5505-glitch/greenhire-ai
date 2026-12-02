"use client";
import Link from "next/link";
import useSWR from "swr";
import { ApiError, fetcher } from "@/lib/api";
import type { Roadmap } from "@/lib/types";
import { PageHeader } from "@/components/page-header";
import { ToolkitTabs } from "@/components/toolkit/toolkit-tabs";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

export default function RoadmapPage() {
  const { data, error } = useSWR<Roadmap>("/toolkit/roadmap", fetcher, { shouldRetryOnError: false });
  return (
    <>
      <PageHeader title="CV & Career Toolkit" description="A 90-day plan for the skills that open jobs in GreenHire ask for most and your profile does not show yet." />
      <ToolkitTabs />
      {error instanceof ApiError && error.status === 404 && <Card className="p-5 text-sm">Create a profile first. <Link className="underline" href="/toolkit">Upload a CV</Link> or add the demo profile.</Card>}
      {error && !(error instanceof ApiError && error.status === 404) && <p className="text-sm text-danger" role="alert">{(error as Error).message}</p>}
      {!data && !error && <p className="text-sm text-muted">Building your plan…</p>}
      {data && (
        <div className="space-y-5">
          <p className="text-sm text-muted">{data.note}</p>
          {data.plan.map((ph) => (
            <Card key={ph.period}>
              <CardHeader><CardTitle>{ph.period}</CardTitle></CardHeader>
              <CardContent className="grid gap-5 md:grid-cols-2">
                {ph.items.map((it) => (
                  <div key={it.skill} className="space-y-2 text-sm">
                    <div className="flex flex-wrap items-center gap-2"><h3 className="font-semibold">{it.skill}</h3>
                      <Badge tone="info">Asked for in {it.jobs} job{it.jobs === 1 ? "" : "s"} ({Math.round(it.share * 100)}%)</Badge></div>
                    <ol className="list-decimal space-y-1 pl-5 text-muted">{it.steps.map((s) => <li key={s}>{s}</li>)}</ol>
                    {it.examples.length > 0 && (
                      <p className="text-xs">Examples: {it.examples.map((e, i) => (
                        <span key={e.id}>{i > 0 && ", "}<Link className="text-primary underline" href={`/jobs/${e.id}`}>{e.title}</Link> ({e.company})</span>))}</p>
                    )}
                  </div>
                ))}
              </CardContent>
            </Card>
          ))}
          {data.strengths.length > 0 && (
            <Card><CardHeader><CardTitle>Already strong</CardTitle></CardHeader>
              <CardContent className="flex flex-wrap gap-1.5">{data.strengths.map((s) => <Badge key={s.skill} tone="success">{s.skill} · {s.jobs} jobs</Badge>)}</CardContent></Card>
          )}
        </div>
      )}
    </>
  );
}
