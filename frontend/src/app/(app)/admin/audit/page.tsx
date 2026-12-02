"use client";
import useSWR from "swr";
import { useState } from "react";
import { fetcher } from "@/lib/api";
import type { AuditItem, Paged } from "@/lib/types";
import { Pager, when } from "@/components/admin/admin-tabs";
import { Card } from "@/components/ui/card";
import { Label } from "@/components/ui/label";

const SIZE = 50;

export default function AdminAuditPage() {
  const [action, setAction] = useState(""), [page, setPage] = useState(1);
  const { data } = useSWR<Paged<AuditItem> & { actions: string[] }>(
    `/admin/audit?page=${page}&size=${SIZE}${action ? `&action=${encodeURIComponent(action)}` : ""}`, fetcher);
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end gap-3">
        <div className="w-full max-w-xs"><Label htmlFor="audit-action">Action</Label>
          <select id="audit-action" className="h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm" value={action}
            onChange={(e) => { setAction(e.target.value); setPage(1); }}>
            <option value="">All actions</option><option value="admin.">All admin actions</option>
            {data?.actions.map((a) => <option key={a} value={a}>{a}</option>)}</select></div>
        <p className="text-sm text-muted" aria-live="polite">{data ? `${data.total} entr${data.total === 1 ? "y" : "ies"}` : "Loading…"}</p>
      </div>
      <Card className="overflow-x-auto">
        <table className="w-full min-w-[40rem] text-sm">
          <thead><tr className="text-left text-xs text-muted">
            <th className="px-4 py-2 font-medium">When</th><th className="px-4 py-2 font-medium">Action</th>
            <th className="px-4 py-2 font-medium">By</th><th className="px-4 py-2 font-medium">Details</th></tr></thead>
          <tbody>
            {data?.items.map((a) => (
              <tr key={a.id} className="border-t border-border align-top">
                <td className="whitespace-nowrap px-4 py-2 text-xs text-muted">{when(a.at)}</td>
                <td className="px-4 py-2 font-mono text-xs">{a.action}</td>
                <td className="px-4 py-2 text-xs">{a.user ?? "System"}{a.ip_address && <span className="block text-muted">{a.ip_address}</span>}</td>
                <td className="px-4 py-2 text-xs text-muted">
                  {a.entity_type && <span className="block">{a.entity_type} {a.entity_id}</span>}
                  {Object.keys(a.details ?? {}).length > 0 && <code className="break-all">{JSON.stringify(a.details)}</code>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
      {data && <Pager page={page} total={data.total} size={SIZE} onPage={setPage} />}
      <p className="text-xs text-muted">The audit log records sign-ins, deletions and every admin change. Entries cannot be edited or removed from the app.</p>
    </div>
  );
}
