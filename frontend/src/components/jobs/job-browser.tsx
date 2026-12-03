"use client";
import Link from "next/link";
import useSWR from "swr";
import { useEffect, useMemo, useState } from "react";
import { BellPlus, ChevronLeft, ChevronRight, Search } from "lucide-react";
import { fetcher, send } from "@/lib/api";
import { ARRANGEMENT_LABEL, CATEGORY_LABEL, INDIA_LABEL, STATUS_LABEL } from "@/lib/labels";
import type { JobFacets, JobItem, JobsPage, SavedSearchItem } from "@/lib/types";
import { Badge, type Tone } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";

export interface JobPreset { categories?: string[]; arrangement?: string; india?: boolean }

const INDIA_TONE: Record<string, Tone> = { yes: "success", no: "neutral", unclear: "warning" };
const selectCls = "h-9 max-w-full min-w-0 rounded-lg border border-border bg-surface px-2 text-sm";

function posted(j: JobItem) {
  const d = j.posted_at !== "Not stated" ? j.posted_at : j.discovered_at?.slice(0, 10);
  return j.posted_at !== "Not stated" ? `Posted ${d}` : d ? `Found ${d}` : "";
}

export function JobCard({ job }: { job: JobItem }) {
  return (
    <Card className="p-4 transition-colors hover:border-primary">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <Link href={`/jobs/${job.id}`} className="font-medium hover:text-primary">{job.title}</Link>
          <p className="text-sm text-muted">{job.company} · {job.location}</p>
        </div>
        <div className="flex items-center gap-1.5">
          {job.match_score != null && <Badge tone={job.match_score >= 70 ? "success" : job.match_score >= 45 ? "info" : "neutral"}>Match {job.match_score}</Badge>}
          <Badge tone={INDIA_TONE[job.india_eligible]}>{INDIA_LABEL[job.india_eligible]}</Badge>
        </div>
      </div>
      <div className="mt-2 flex flex-wrap gap-1.5">
        <Badge>{ARRANGEMENT_LABEL[job.work_arrangement] ?? job.work_arrangement}</Badge>
        {job.categories.slice(0, 3).map((c) => <Badge key={c} tone="info">{CATEGORY_LABEL[c] ?? c}</Badge>)}
        {job.verification_status !== "open_unverified" && <Badge tone={job.verification_status === "verified_open" ? "success" : "warning"}>{STATUS_LABEL[job.verification_status]}</Badge>}
      </div>
      {job.description_excerpt && <p className="mt-2 line-clamp-2 text-sm text-muted">{job.description_excerpt}</p>}
      <p className="mt-2 text-xs text-muted">
        Salary: {job.salary} · {posted(job)} · via {job.source?.name ?? "unknown source"}
      </p>
    </Card>
  );
}

export function JobBrowser({ preset = {} }: { preset?: JobPreset }) {
  const [q, setQ] = useState("");
  const [applied, setApplied] = useState("");
  const [category, setCategory] = useState("");
  const [arrangement, setArrangement] = useState(preset.arrangement ?? "");
  const [india, setIndia] = useState(!!preset.india);
  const [days, setDays] = useState("");
  const [source, setSource] = useState("");
  const [salary, setSalary] = useState(false);
  const [sort, setSort] = useState("newest");
  const [page, setPage] = useState(1);
  const { data: facets } = useSWR<JobFacets>("/jobs/facets", fetcher);
  const [saving, setSaving] = useState(false);
  const [saveName, setSaveName] = useState("");
  const [saveAlert, setSaveAlert] = useState(true);
  const [saveMsg, setSaveMsg] = useState<{ ok: boolean; text: string } | null>(null);

  // Links from alerts: ?saved=<id> opens a saved search, ?sort=match sorts by match
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    if (params.get("sort") === "match") setSort("match");
    const id = params.get("saved");
    if (!id) return;
    fetcher<SavedSearchItem>(`/saved-searches/${id}`).then((s) => {
      const f = s.filters as Record<string, unknown>;
      const first = (k: string) => (Array.isArray(f[k]) ? String((f[k] as unknown[])[0] ?? "") : "");
      setQ(s.query ?? ""); setApplied(s.query ?? ""); setCategory(first("category")); setArrangement(first("arrangement"));
      setSource(first("source")); setIndia(!!f.india_eligible); setSalary(!!f.salary_disclosed);
      setDays(f.posted_within_days ? String(f.posted_within_days) : ""); setPage(1);
    }).catch(() => setSaveMsg({ ok: false, text: "That saved search no longer exists." }));
  }, []);

  async function saveSearch(e: React.FormEvent) {
    e.preventDefault(); setSaveMsg(null);
    const cats = category ? [category] : preset.categories ?? [];
    const filters: Record<string, unknown> = {};
    if (cats.length) filters.category = cats;
    if (arrangement) filters.arrangement = [arrangement];
    if (source) filters.source = [source];
    if (india) filters.india_eligible = true;
    if (salary) filters.salary_disclosed = true;
    if (days) filters.posted_within_days = Number(days);
    try {
      await send("/saved-searches", "POST", { name: saveName.trim() || applied || "My search", query: applied || null, filters, alerts_enabled: saveAlert });
      setSaving(false); setSaveName("");
      setSaveMsg({ ok: true, text: saveAlert ? "Saved. You'll be told about new jobs that match." : "Saved." });
    } catch (err) { setSaveMsg({ ok: false, text: (err as Error).message }); }
  }

  const key = useMemo(() => {
    const p = new URLSearchParams();
    if (applied) p.set("q", applied);
    const cats = category ? [category] : preset.categories ?? [];
    cats.forEach((c) => p.append("category", c));
    if (arrangement) p.append("arrangement", arrangement);
    if (india) p.set("india_eligible", "true");
    if (days) p.set("posted_within_days", days);
    if (source) p.append("source", source);
    if (salary) p.set("salary_disclosed", "true");
    p.set("sort", sort); p.set("page", String(page)); p.set("page_size", "20");
    return `/jobs?${p.toString()}`;
  }, [applied, category, arrangement, india, days, source, salary, sort, page, preset.categories]);
  const { data, error, isLoading } = useSWR<JobsPage>(key, fetcher, { keepPreviousData: true });
  const reset = <T,>(set: (v: T) => void) => (v: T) => { set(v); setPage(1); };
  const pages = data ? Math.max(1, Math.ceil(data.total / data.page_size)) : 1;
  const categoryOptions = (facets?.categories ?? []).filter((c) => !preset.categories || preset.categories.includes(c.key));

  return (
    <div className="space-y-4">
      <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); setApplied(q.trim()); setPage(1); }}>
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted" />
          <Input aria-label="Search jobs" className="pl-9" value={q} maxLength={300} onChange={(e) => setQ(e.target.value)}
            placeholder='e.g. carbon AND (MRV OR "soil carbon") -senior' />
        </div>
        <Button type="submit">Search</Button>
      </form>
      <p className="text-xs text-muted">Use AND, OR, NOT (or a minus sign), brackets and &quot;exact phrases&quot;. Words side by side must all match.</p>
      <div className="flex flex-wrap items-center gap-2">
        <select aria-label="Sector" className={selectCls} value={category} onChange={(e) => reset(setCategory)(e.target.value)}>
          <option value="">{preset.categories ? "All sectors on this page" : "All sectors"}</option>
          {categoryOptions.map((c) => <option key={c.key} value={c.key}>{CATEGORY_LABEL[c.key] ?? c.key} ({c.count})</option>)}
        </select>
        <select aria-label="Work arrangement" className={selectCls} value={arrangement} onChange={(e) => reset(setArrangement)(e.target.value)}>
          <option value="">Any arrangement</option>
          {Object.entries(ARRANGEMENT_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <select aria-label="Posted within" className={selectCls} value={days} onChange={(e) => reset(setDays)(e.target.value)}>
          <option value="">Any date</option><option value="1">Last 24 hours</option><option value="7">Last 7 days</option>
          <option value="30">Last 30 days</option>
        </select>
        <select aria-label="Source" className={selectCls} value={source} onChange={(e) => reset(setSource)(e.target.value)}>
          <option value="">All sources</option>
          {(facets?.sources ?? []).map((s) => <option key={s.key} value={s.key}>{s.name} ({s.count})</option>)}
        </select>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" className="size-4 accent-[var(--primary)]" checked={india} onChange={(e) => reset(setIndia)(e.target.checked)} />Open to India</label>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" className="size-4 accent-[var(--primary)]" checked={salary} onChange={(e) => reset(setSalary)(e.target.checked)} />Salary disclosed</label>
        <select aria-label="Sort" className={`${selectCls} ml-auto`} value={sort} onChange={(e) => reset(setSort)(e.target.value)}>
          <option value="newest">Newest first</option><option value="relevance">Most relevant</option>
          {data?.match_profile && <option value="match">Best match for me</option>}
        </select>
      </div>

      {error && <Card className="p-4 text-sm text-danger" role="alert">{(error as Error).message}</Card>}
      {!error && data && (
        <p className="text-sm text-muted" aria-live="polite">{data.total} job{data.total === 1 ? "" : "s"}{isLoading ? " · updating…" : ""}
          {data.match_profile ? ` · match scores for “${data.match_profile.label}”` : ""}</p>
      )}
      <div className="flex flex-wrap items-center gap-2">
        {!saving && <Button type="button" size="sm" variant="secondary" onClick={() => setSaving(true)}><BellPlus className="size-4" aria-hidden />Save search</Button>}
        {saving && (
          <form onSubmit={saveSearch} className="flex flex-wrap items-center gap-2">
            <Input aria-label="Name for this search" className="h-9 w-56 max-w-full" placeholder={applied || "My search"} value={saveName} onChange={(e) => setSaveName(e.target.value)} />
            <label className="flex items-center gap-1.5 text-sm"><input type="checkbox" checked={saveAlert} onChange={(e) => setSaveAlert(e.target.checked)} />Alert me about new jobs</label>
            <Button size="sm">Save</Button><Button type="button" size="sm" variant="ghost" onClick={() => setSaving(false)}>Cancel</Button>
          </form>
        )}
        {saveMsg && <p className={saveMsg.ok ? "text-sm text-primary" : "text-sm text-danger"} role={saveMsg.ok ? "status" : "alert"}>{saveMsg.text}
          {saveMsg.ok && <> <Link className="underline" href="/notifications?tab=searches">Manage</Link></>}</p>}
      </div>
      {!error && data && !data.match_profile && (
        <p className="text-xs text-muted"><Link className="underline" href="/toolkit">Add a profile</Link> to see a match score on every job.</p>
      )}
      {!error && data?.total === 0 && (
        <Card className="p-8 text-center text-sm text-muted">
          {facets?.total === 0
            ? <>No jobs have been collected yet. An admin can turn on a source and click Run now under <Link className="underline" href="/admin/sources">Admin &gt; Sources</Link>.</>
            : "No jobs match these filters. Try fewer words or clear a filter."}
        </Card>
      )}
      <div className="space-y-3">{data?.items.map((j) => <JobCard key={j.id} job={j} />)}</div>
      {data && pages > 1 && (
        <div className="flex items-center justify-center gap-3">
          <Button variant="secondary" size="sm" disabled={page <= 1} onClick={() => setPage(page - 1)}><ChevronLeft className="size-4" />Previous</Button>
          <span className="text-sm text-muted">Page {page} of {pages}</span>
          <Button variant="secondary" size="sm" disabled={page >= pages} onClick={() => setPage(page + 1)}>Next<ChevronRight className="size-4" /></Button>
        </div>
      )}
      {isLoading && !data && <p className="text-sm text-muted">Loading jobs…</p>}
    </div>
  );
}
