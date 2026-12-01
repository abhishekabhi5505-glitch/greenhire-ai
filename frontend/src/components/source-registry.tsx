"use client";
import useSWR from "swr";
import { ExternalLink } from "lucide-react";
import { useMemo, useState } from "react";
import { fetcher } from "@/lib/api";
import type { Source, SourceStatus } from "@/lib/types";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { SourceStatusBadge, SOURCE_STATUS_LABEL } from "@/components/source-status-badge";
import { cn } from "@/lib/utils";

const REGION_LABEL: Record<string, string> = { global: "Global", india: "India", org: "NGO / Multilateral", company: "Employers" };

export function SourceRegistry() {
  const { data, error, isLoading } = useSWR<Source[]>("/sources", fetcher);
  const [q, setQ] = useState("");
  const [status, setStatus] = useState<SourceStatus | "all">("all");
  const rows = useMemo(() => (data ?? []).filter((s) =>
    (status === "all" || s.status === status) && s.name.toLowerCase().includes(q.toLowerCase())), [data, q, status]);
  const counts = useMemo(() => (data ?? []).reduce<Record<string, number>>((a, s) => ((a[s.status] = (a[s.status] ?? 0) + 1), a), {}), [data]);

  if (error) return <Card className="p-5 text-sm text-danger">Could not load the source registry: {String(error.message)}. Is the backend running?</Card>;
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2">
        {(["all", "fully_integrated", "partially_integrated", "awaiting_credentials", "temporarily_failing", "unavailable"] as const).map((s) => (
          <button key={s} onClick={() => setStatus(s)}
            className={cn("rounded-full border px-3 py-1 text-xs", status === s ? "border-primary bg-primary-soft text-primary" : "border-border text-muted hover:text-foreground")}>
            {s === "all" ? `All (${data?.length ?? 0})` : `${SOURCE_STATUS_LABEL[s]} (${counts[s] ?? 0})`}
          </button>
        ))}
      </div>
      <Input placeholder="Filter sources by name" value={q} onChange={(e) => setQ(e.target.value)} className="max-w-sm" />
      <Card className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="text-left text-xs text-muted border-b border-border">
            <tr><th className="px-4 py-3 font-medium">Source</th><th className="px-4 py-3 font-medium">Region</th>
              <th className="px-4 py-3 font-medium">Status</th><th className="px-4 py-3 font-medium">Access method and notes</th></tr>
          </thead>
          <tbody>
            {isLoading && <tr><td colSpan={4} className="px-4 py-6 text-muted">Loading…</td></tr>}
            {rows.map((s) => (
              <tr key={s.key} className="border-b border-border last:border-0 align-top">
                <td className="px-4 py-3 font-medium">
                  {s.homepage_url ? <a href={s.homepage_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 hover:text-primary">{s.name}<ExternalLink className="size-3" /></a> : s.name}
                </td>
                <td className="px-4 py-3 text-muted whitespace-nowrap">{REGION_LABEL[s.region] ?? s.region}</td>
                <td className="px-4 py-3"><SourceStatusBadge status={s.status} /></td>
                <td className="px-4 py-3 text-muted max-w-xl"><div>{s.access_method}</div>{s.status_reason && <div className="mt-1 text-xs">{s.status_reason}</div>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  );
}
