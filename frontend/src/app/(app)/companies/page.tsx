"use client";
import Link from "next/link";
import useSWR from "swr";
import { useState } from "react";
import { Search } from "lucide-react";
import { ApiError, fetcher } from "@/lib/api";
import { CATEGORY_LABEL } from "@/lib/labels";
import type { CompanyItem, PotentialEmployer } from "@/lib/types";
import { PageHeader } from "@/components/page-header";
import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { cn } from "@/lib/utils";

function Cats({ cats }: { cats: string[] }) {
  return <>{cats.slice(0, 4).map((c) => <Badge key={c} tone="info">{CATEGORY_LABEL[c] ?? c}</Badge>)}</>;
}

function Potential() {
  const { data, error } = useSWR<{ profile: { label: string }; items: PotentialEmployer[]; note: string }>(
    "/companies/potential", fetcher, { shouldRetryOnError: false });
  if (error instanceof ApiError && error.status === 404) {
    return <Card className="p-6 text-sm">Potential Employers are ranked for your profile. <Link className="underline" href="/toolkit">Upload a CV</Link> or add the demo profile first.</Card>;
  }
  if (error) return <Card className="p-6 text-sm text-danger" role="alert">{(error as Error).message}</Card>;
  if (!data) return <p className="text-sm text-muted">Ranking organisations…</p>;
  const groups: { title: string; list: PotentialEmployer[] }[] = [
    { title: "Hiring now", list: data.items.filter((c) => c.open_jobs > 0) },
    { title: "Worth approaching, no open roles right now", list: data.items.filter((c) => c.open_jobs === 0) },
  ];
  if (!data.items.length) return <Card className="p-6 text-sm text-muted">No organisations match your profile&apos;s sectors yet. Add skills or target roles to your profile.</Card>;
  return (
    <div className="space-y-3">
      <p className="text-xs text-muted">For &ldquo;{data.profile.label}&rdquo;. {data.note}</p>
      {groups.map(({ title, list }) => list.length > 0 && (
          <section key={title} className="space-y-3">
            <h2 className="pt-2 text-sm font-semibold">{title}</h2>
            {list.map((c) => (
              <Card key={c.id} className="p-4">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div className="min-w-0">
              <Link href={`/companies/${c.id}`} className="font-medium hover:text-primary">{c.name}</Link>
              <div className="mt-1 flex flex-wrap gap-1.5"><Cats cats={c.categories} />{c.is_watch_list && <Badge>Watch list</Badge>}</div>
            </div>
            <Badge tone={c.open_jobs ? "success" : "neutral"}>{c.open_jobs ? `${c.open_jobs} open role${c.open_jobs === 1 ? "" : "s"}` : "No open roles now"}</Badge>
          </div>
          <ul className="mt-2 list-disc space-y-0.5 pl-5 text-sm text-muted">{c.reasons.map((r) => <li key={r}>{r}</li>)}</ul>
          <p className="mt-2 text-sm"><span className="font-medium">Next step:</span> {c.suggested_action}
            {c.best_job && <> <Link className="text-primary underline" href={`/jobs/${c.best_job.id}`}>See the best match</Link></>}
            {!c.open_jobs && c.careers_url && <> <a className="text-primary underline" href={c.careers_url} target="_blank" rel="noopener noreferrer nofollow">Careers page</a></>}</p>
        </Card>
            ))}
          </section>
      ))}
    </div>
  );
}

function AllCompanies() {
  const [q, setQ] = useState("");
  const [applied, setApplied] = useState("");
  const [hiring, setHiring] = useState(false);
  const { data, error } = useSWR<{ items: CompanyItem[]; total: number }>(
    `/companies?page_size=100${applied ? `&q=${encodeURIComponent(applied)}` : ""}${hiring ? "&hiring=true" : ""}`, fetcher);
  return (
    <div className="space-y-3">
      <form className="flex flex-wrap items-center gap-3" onSubmit={(e) => { e.preventDefault(); setApplied(q.trim()); }}>
        <div className="relative w-full max-w-sm">
          <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted" />
          <Input aria-label="Search companies" className="pl-9" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Company name" />
        </div>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" className="size-4 accent-[var(--primary)]" checked={hiring} onChange={(e) => setHiring(e.target.checked)} />Hiring now</label>
      </form>
      {error && <Card className="p-4 text-sm text-danger" role="alert">{(error as Error).message}</Card>}
      {data && <p className="text-sm text-muted" aria-live="polite">{data.total} organisation{data.total === 1 ? "" : "s"}</p>}
      <Card className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="border-b border-border text-left text-xs text-muted">
            <tr><th className="px-4 py-3 font-medium">Organisation</th><th className="px-4 py-3 font-medium">Sectors</th>
              <th className="px-4 py-3 font-medium">Open roles</th><th className="px-4 py-3 font-medium">Found via</th></tr>
          </thead>
          <tbody>
            {data?.items.map((c) => (
              <tr key={c.id} className="border-b border-border align-top last:border-0">
                <td className="px-4 py-3"><Link href={`/companies/${c.id}`} className="font-medium hover:text-primary">{c.name}</Link></td>
                <td className="px-4 py-3"><div className="flex flex-wrap gap-1"><Cats cats={c.categories} /></div></td>
                <td className="px-4 py-3 tabular-nums">{c.open_jobs}{c.india_eligible_jobs ? <span className="text-xs text-muted"> ({c.india_eligible_jobs} India)</span> : null}</td>
                <td className="px-4 py-3 text-xs text-muted">{c.is_watch_list ? "Watch list" : c.discovered_via}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  );
}

export default function CompaniesPage() {
  const [tab, setTab] = useState<"potential" | "all">("potential");
  return (
    <>
      <PageHeader title="Companies" description="Climate employers, NGOs and development organisations, including potential employers with no current vacancies." />
      <div className="mb-4 flex gap-2" role="tablist">
        {([["potential", "Potential employers"], ["all", "All organisations"]] as const).map(([k, label]) => (
          <button key={k} role="tab" aria-selected={tab === k} onClick={() => setTab(k)}
            className={cn("rounded-full border px-3 py-1 text-sm", tab === k ? "border-primary bg-primary-soft text-primary" : "border-border text-muted hover:text-foreground")}>{label}</button>
        ))}
      </div>
      {tab === "potential" ? <Potential /> : <AllCompanies />}
    </>
  );
}
