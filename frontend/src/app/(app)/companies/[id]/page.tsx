"use client";
import Link from "next/link";
import useSWR from "swr";
import { useParams } from "next/navigation";
import { ArrowLeft, ExternalLink } from "lucide-react";
import { ApiError, fetcher } from "@/lib/api";
import { CATEGORY_LABEL, INDIA_LABEL } from "@/lib/labels";
import type { CompanyDetail } from "@/lib/types";
import { RecruiterTable } from "@/components/recruiter-table";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

const isUrl = (v: string) => /^https?:\/\//.test(v);

export default function CompanyPage() {
  const { id } = useParams<{ id: string }>();
  const { data: c, error } = useSWR<CompanyDetail>(`/companies/${id}`, fetcher, { shouldRetryOnError: false });
  if (error) return <Card className="p-6 text-sm" role="alert">{error instanceof ApiError && error.status === 404 ? "This organisation is not in GreenHire." : (error as Error).message} <Link className="underline" href="/companies">Back to companies</Link></Card>;
  if (!c) return <p className="text-sm text-muted">Loading…</p>;
  return (
    <div className="space-y-6">
      <Link href="/companies" className="inline-flex items-center gap-1 text-sm text-muted hover:text-foreground"><ArrowLeft className="size-4" />All companies</Link>
      <div>
        <h1 className="text-xl font-semibold tracking-tight">{c.name}</h1>
        <p className="mt-1 text-sm text-muted">{c.is_watch_list ? "On your watch list" : `Found via ${c.discovered_via}`} · Country: {c.country}</p>
        <div className="mt-2 flex flex-wrap gap-1.5">{c.categories.map((k) => <Badge key={k} tone="info">{CATEGORY_LABEL[k] ?? k}</Badge>)}</div>
        {c.description && <p className="mt-3 max-w-3xl text-sm">{c.description}</p>}
      </div>
      <div className="grid gap-6 lg:grid-cols-[1fr_340px]">
        <div className="space-y-6">
          <Card>
            <CardHeader><CardTitle>Open roles in GreenHire ({c.open_jobs})</CardTitle></CardHeader>
            <CardContent className="space-y-2 text-sm">
              {c.jobs.length === 0 && <p className="text-muted">No open roles found right now. {c.careers_url ? <a className="text-primary underline" href={c.careers_url} target="_blank" rel="noopener noreferrer nofollow">Check their careers page</a> : "GreenHire hasn't found their careers page yet."}</p>}
              {c.jobs.map((j) => (
                <div key={j.id} className="flex flex-wrap items-center justify-between gap-2 border-b border-border pb-2 last:border-0">
                  <div className="min-w-0"><Link className="font-medium hover:text-primary" href={`/jobs/${j.id}`}>{j.title}</Link>
                    <p className="text-xs text-muted">{j.location} · Salary: {j.salary}</p></div>
                  <Badge tone={j.india_eligible === "yes" ? "success" : j.india_eligible === "no" ? "neutral" : "warning"}>{INDIA_LABEL[j.india_eligible]}</Badge>
                </div>
              ))}
            </CardContent>
          </Card>
          <Card>
            <CardHeader><CardTitle>Recruitment contacts</CardTitle></CardHeader>
            {c.recruiters.length ? <RecruiterTable rows={c.recruiters} showCompany={false} />
              : <CardContent className="text-sm text-muted">None published. GreenHire never guesses names, emails or LinkedIn profiles.</CardContent>}
          </Card>
        </div>
        <Card>
          <CardHeader><CardTitle>What we know, and from where</CardTitle></CardHeader>
          <CardContent className="space-y-3 text-sm">
            {c.facts.length === 0 && <p className="text-muted">Nothing researched yet.</p>}
            {c.facts.map((f) => (
              <div key={f.field}>
                <p className="text-xs text-muted">{f.field} {f.verified ? <Badge tone="success">Checked</Badge> : <Badge tone="warning">Not checked</Badge>}</p>
                {isUrl(f.value) ? <a className="break-all text-primary underline" href={f.value} target="_blank" rel="noopener noreferrer nofollow">{f.value}</a> : <p>{f.value}</p>}
                {f.source && <p className="text-xs text-muted">Source: {isUrl(f.source) ? <a className="inline-flex items-center gap-0.5 underline" href={f.source} target="_blank" rel="noopener noreferrer nofollow">{f.source}<ExternalLink className="size-3" /></a> : f.source}</p>}
              </div>
            ))}
            {c.research_errors.length > 0 && <div className="text-xs text-muted"><p className="font-medium">Last research run</p><ul className="list-disc pl-4">{c.research_errors.map((e) => <li key={e}>{e}</li>)}</ul></div>}
            <p className="text-xs text-muted">Last researched: {c.last_researched_at ? c.last_researched_at.slice(0, 10) : "never"}</p>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
