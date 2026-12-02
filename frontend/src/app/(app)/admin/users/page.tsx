"use client";
import useSWR from "swr";
import { useState } from "react";
import { fetcher, send } from "@/lib/api";
import type { AdminUser, Paged } from "@/lib/types";
import { Pager, when } from "@/components/admin/admin-tabs";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";

const SIZE = 25;

export default function AdminUsersPage() {
  const [q, setQ] = useState(""), [page, setPage] = useState(1), [err, setErr] = useState<string | null>(null);
  const key = `/admin/users?page=${page}&size=${SIZE}${q.trim() ? `&q=${encodeURIComponent(q.trim())}` : ""}`;
  const { data, mutate } = useSWR<Paged<AdminUser>>(key, fetcher);

  async function patch(u: AdminUser, body: Partial<Pick<AdminUser, "role" | "is_active">>) {
    setErr(null);
    try { await send(`/admin/users/${u.id}`, "PATCH", body); mutate(); }
    catch (e) { setErr(e instanceof Error ? e.message : "Could not update"); }
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <label htmlFor="user-q" className="sr-only">Search users</label>
        <Input id="user-q" placeholder="Search by email or name" value={q} className="max-w-sm"
          onChange={(e) => { setQ(e.target.value); setPage(1); }} />
        <p className="text-sm text-muted" aria-live="polite">{data ? `${data.total} user${data.total === 1 ? "" : "s"}` : "Loading…"}</p>
      </div>
      {err && <p role="alert" className="text-sm text-danger">{err}</p>}
      <ul className="space-y-2">
        {data?.items.map((u) => (
          <li key={u.id}>
            <Card className="flex flex-wrap items-start justify-between gap-3 p-4">
              <div className="min-w-0">
                <p className="break-all text-sm font-medium">{u.email}{u.is_you && <span className="text-muted"> (you)</span>}</p>
                <p className="text-xs text-muted">{u.full_name || "No name"} · joined {when(u.created_at)} · last sign-in {when(u.last_login_at)}</p>
                <div className="mt-2 flex flex-wrap gap-1.5">
                  <Badge tone={u.role === "admin" ? "info" : "neutral"}>{u.role === "admin" ? "Admin" : "User"}</Badge>
                  <Badge tone={u.is_active ? "success" : "danger"}>{u.is_active ? "Active" : "Disabled"}</Badge>
                  <Badge>{u.profiles} profile{u.profiles === 1 ? "" : "s"}</Badge>
                  <Badge>{u.applications} application{u.applications === 1 ? "" : "s"}</Badge>
                  <Badge tone={u.ai_consent ? "info" : "neutral"}>{u.ai_consent ? "AI consent given" : "No AI consent"}</Badge>
                </div>
              </div>
              {!u.is_you && (
                <div className="flex flex-wrap gap-2">
                  <Button size="sm" variant="secondary" onClick={() => patch(u, { role: u.role === "admin" ? "user" : "admin" })}>
                    {u.role === "admin" ? "Remove admin" : "Make admin"}</Button>
                  <Button size="sm" variant={u.is_active ? "danger" : "secondary"} onClick={() => patch(u, { is_active: !u.is_active })}>
                    {u.is_active ? "Disable" : "Enable"}</Button>
                </div>
              )}
            </Card>
          </li>
        ))}
      </ul>
      {data && <Pager page={page} total={data.total} size={SIZE} onPage={setPage} />}
      <p className="text-xs text-muted">Disabling an account signs that person out at once and blocks sign-in. Their data stays until they delete it. You cannot change your own account here.</p>
    </div>
  );
}
