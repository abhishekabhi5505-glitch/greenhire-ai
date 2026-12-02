"use client";
import Link from "next/link";
import useSWR from "swr";
import { fetcher } from "@/lib/api";
import type { Board } from "@/lib/types";

/** Pick one of the GreenHire jobs on the user's tracker. Drafts and the ATS check need a real posting. */
export function JobPicker({ value, onChange, extra }: {
  value: string; onChange: (id: string) => void; extra?: { id: string; label: string } | null;
}) {
  const { data } = useSWR<Board>("/applications", fetcher);
  const cards = (data?.columns ?? []).flatMap((c) => c.cards).filter((c) => c.job_id);
  const options = [...(extra && !cards.some((c) => c.job_id === extra.id) ? [{ id: extra.id, label: extra.label }] : []),
    ...cards.map((c) => ({ id: c.job_id!, label: `${c.job_title}, ${c.company_name} (${c.stage_label})` }))];
  if (data && !options.length) {
    return <p className="text-sm text-muted">Track a job first: open one from <Link className="underline" href="/jobs">Jobs</Link> and press &ldquo;Track this job&rdquo;.</p>;
  }
  return (
    <label className="block min-w-0">
      <span className="mb-1 block text-sm font-medium">Job</span>
      <select value={value} onChange={(e) => onChange(e.target.value)}
        className="h-10 w-full max-w-full min-w-0 rounded-lg border border-border bg-surface px-3 text-sm">
        <option value="">Choose a tracked job…</option>
        {options.map((o) => <option key={o.id} value={o.id}>{o.label}</option>)}
      </select>
    </label>
  );
}
