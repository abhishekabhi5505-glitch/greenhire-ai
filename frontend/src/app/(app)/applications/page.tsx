"use client";
import useSWR from "swr";
import { useState } from "react";
import { Plus } from "lucide-react";
import { fetcher, send } from "@/lib/api";
import type { AppDetail, Board } from "@/lib/types";
import { PageHeader } from "@/components/page-header";
import { KanbanBoard } from "@/components/applications/board";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

function AddForm({ onAdded }: { onAdded: () => void }) {
  const [title, setTitle] = useState(""), [company, setCompany] = useState(""), [url, setUrl] = useState("");
  const [err, setErr] = useState<string | null>(null), [busy, setBusy] = useState(false);
  async function submit(e: React.FormEvent) {
    e.preventDefault(); setBusy(true); setErr(null);
    try {
      await send<AppDetail>("/applications", "POST", { job_title: title, company_name: company, job_url: url || null });
      setTitle(""); setCompany(""); setUrl(""); onAdded();
    } catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  }
  return (
    <Card className="mb-5 p-4">
      <form onSubmit={submit} className="grid gap-3 sm:grid-cols-[1fr_1fr_1fr_auto] sm:items-end">
        <div><Label htmlFor="t">Job title</Label><Input id="t" required value={title} onChange={(e) => setTitle(e.target.value)} /></div>
        <div><Label htmlFor="c">Organisation</Label><Input id="c" required value={company} onChange={(e) => setCompany(e.target.value)} /></div>
        <div><Label htmlFor="u">Link (optional)</Label><Input id="u" type="url" placeholder="https://" value={url} onChange={(e) => setUrl(e.target.value)} /></div>
        <Button disabled={busy}>Add</Button>
      </form>
      <p className="mt-2 text-xs text-muted">For roles you found outside GreenHire. To track a GreenHire job, use &ldquo;Track this job&rdquo; on its page.</p>
      {err && <p className="mt-2 text-sm text-danger" role="alert">{err}</p>}
    </Card>
  );
}

export default function ApplicationsPage() {
  const { data, error, mutate } = useSWR<Board>("/applications", fetcher);
  const [adding, setAdding] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  return (
    <>
      <PageHeader title="My Applications"
        description="Drag cards between stages, or use the menu on each card. GreenHire records what you did. It never applies or messages anyone for you."
        actions={<Button variant="secondary" onClick={() => setAdding((v) => !v)}><Plus className="size-4" aria-hidden />Add a role by hand</Button>} />
      {adding && <AddForm onAdded={() => { mutate(); setAdding(false); }} />}
      {err && <p className="mb-3 text-sm text-danger" role="alert">{err}</p>}
      {error && <p className="text-sm text-danger" role="alert">{(error as Error).message}</p>}
      {!data && !error && <p className="text-sm text-muted">Loading your board…</p>}
      {data && (
        <>
          <p className="mb-3 text-sm text-muted" aria-live="polite">
            {data.total} application{data.total === 1 ? "" : "s"}
            {data.follow_ups_due > 0 && <>, <span className="font-medium text-warning">{data.follow_ups_due} follow-up{data.follow_ups_due === 1 ? "" : "s"} due</span></>}
          </p>
          {data.total === 0 && (
            <Card className="mb-4 p-4 text-sm text-muted">Nothing tracked yet. Open a job and press &ldquo;Track this job&rdquo;, or add a role by hand.</Card>
          )}
          <KanbanBoard board={data} onChange={(b) => { setErr(null); mutate(b, { revalidate: false }); }} onError={setErr} />
        </>
      )}
    </>
  );
}
