"use client";
import useSWR from "swr";
import { useState } from "react";
import { fetcher } from "@/lib/api";
import type { ErrorItem } from "@/lib/types";
import { when } from "@/components/admin/admin-tabs";
import { Badge, type Tone } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { cn } from "@/lib/utils";

const KINDS: { key: ErrorItem["kind"] | ""; label: string }[] = [
  { key: "", label: "All" }, { key: "server", label: "Server" }, { key: "agent", label: "Agent runs" },
  { key: "source", label: "Sources" }, { key: "email", label: "Email" },
];
const TONE: Record<ErrorItem["kind"], Tone> = { server: "danger", agent: "warning", source: "warning", email: "info" };
const LABEL: Record<ErrorItem["kind"], string> = { server: "Server", agent: "Agent", source: "Source", email: "Email" };

export default function AdminErrorsPage() {
  const [kind, setKind] = useState(""), [days, setDays] = useState(7);
  const { data } = useSWR<ErrorItem[]>(`/admin/errors?days=${days}${kind ? `&kind=${kind}` : ""}`, fetcher, { refreshInterval: 60000 });
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <div role="group" aria-label="Error type" className="flex flex-wrap gap-1">
          {KINDS.map((k) => (
            <button key={k.key} aria-pressed={kind === k.key} onClick={() => setKind(k.key)}
              className={cn("rounded-full border px-3 py-1 text-sm", kind === k.key ? "border-primary bg-primary-soft text-primary" : "border-border text-muted hover:text-foreground")}>{k.label}</button>
          ))}
        </div>
        <label className="ml-auto flex items-center gap-2 text-sm text-muted">Show
          <select className="h-9 rounded-lg border border-border bg-surface px-2 text-sm text-foreground" value={days} onChange={(e) => setDays(Number(e.target.value))}>
            <option value={1}>24 hours</option><option value={7}>7 days</option><option value={30}>30 days</option></select></label>
      </div>
      {!data ? <p className="text-sm text-muted">Loading…</p> : !data.length ? (
        <Card className="p-5 text-sm text-muted">No errors in this period.</Card>
      ) : (
        <ul className="space-y-2">
          {data.map((e) => (
            <li key={`${e.kind}-${e.id}-${e.at}`}>
              <Card className="p-4">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <p className="min-w-0 break-words text-sm font-medium">{e.title}</p>
                  <Badge tone={TONE[e.kind]}>{LABEL[e.kind]}</Badge>
                </div>
                <p className="text-xs text-muted">{when(e.at)}</p>
                {e.detail && <p className="mt-2 break-words text-sm text-muted">{e.detail}</p>}
                {e.traceback && (
                  <details className="mt-2"><summary className="cursor-pointer text-xs text-muted">Traceback</summary>
                    <pre className="mt-1 max-h-72 overflow-auto rounded-lg bg-surface-2 p-2 text-xs">{e.traceback}</pre></details>
                )}
              </Card>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
