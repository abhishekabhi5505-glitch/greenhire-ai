"use client";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import useSWR from "swr";
import { useEffect, useState } from "react";
import { ArrowLeft, Copy, Download, Trash2 } from "lucide-react";
import { API_BASE, fetcher, send } from "@/lib/api";
import type { DocFull } from "@/lib/types";
import { PageHeader } from "@/components/page-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Textarea } from "@/components/ui/textarea";

function Chips({ title, items, tone }: { title: string; items?: string[]; tone?: "warning" | "neutral" | "success" }) {
  if (!items?.length) return null;
  return (
    <div><p className="mb-1.5 text-xs font-medium uppercase tracking-wide text-muted">{title}</p>
      <div className="flex flex-wrap gap-1.5">{items.map((i) => <Badge key={i} tone={tone}>{i}</Badge>)}</div></div>
  );
}

export default function DraftPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const { data: doc, error, mutate } = useSWR<DocFull>(`/documents/${id}`, fetcher);
  const [text, setText] = useState("");
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  useEffect(() => { if (doc) setText(doc.content); }, [doc]);
  if (error) return <p className="text-sm text-danger" role="alert">{(error as Error).message}</p>;
  if (!doc) return <p className="text-sm text-muted">Loading draft…</p>;
  const m = doc.meta;
  const dirty = text !== doc.content;
  const isNote = doc.kind === "linkedin_note";

  async function save() {
    setMsg(null);
    try { await mutate(await send<DocFull>(`/documents/${id}`, "PATCH", { content: text }), { revalidate: false }); setMsg({ ok: true, text: "Saved" }); }
    catch (e) { setMsg({ ok: false, text: (e as Error).message }); }
  }
  async function copy() {
    try { await navigator.clipboard.writeText(text); setMsg({ ok: true, text: "Copied to your clipboard" }); }
    catch { setMsg({ ok: false, text: "Your browser blocked copying. Select the text and copy it instead." }); }
  }

  return (
    <>
      <Link href={doc.application_id ? `/applications/${doc.application_id}` : "/toolkit/drafts"} className="mb-3 inline-flex items-center gap-1 text-sm text-muted hover:text-foreground">
        <ArrowLeft className="size-4" aria-hidden />{doc.application_id ? "Application" : "Drafts"}</Link>
      <PageHeader title={doc.title} description={m.never_sent} actions={
        <Badge tone={doc.generated_by === "claude" ? "info" : "neutral"}>{doc.generated_by === "claude" ? "Polished by Claude" : "Built by rules from your profile"}</Badge>} />
      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_320px]">
        <Card>
          <CardContent className="space-y-3 pt-5">
            <label htmlFor="draft" className="sr-only">Draft text</label>
            <Textarea id="draft" value={text} onChange={(e) => setText(e.target.value)} spellCheck
              className={isNote ? "min-h-40" : "min-h-[28rem] font-mono text-[13px] leading-relaxed"} />
            {isNote && <p className={text.length > 300 ? "text-xs text-danger" : "text-xs text-muted"}>{text.length} of 300 characters</p>}
            <div className="flex flex-wrap gap-2">
              <Button onClick={save} disabled={!dirty}>Save changes</Button>
              <Button variant="secondary" onClick={copy}><Copy className="size-4" aria-hidden />Copy</Button>
              {(["docx", "pdf", "txt"] as const).map((f) => (
                <a key={f} href={`${API_BASE}/documents/${id}/export?format=${f}`} aria-disabled={dirty}
                  className="inline-flex h-10 items-center gap-2 rounded-lg border border-border bg-surface px-4 text-sm font-medium hover:bg-surface-2">
                  <Download className="size-4" aria-hidden />{f.toUpperCase()}</a>
              ))}
              <Button variant="ghost" onClick={async () => {
                if (!window.confirm("Delete this draft?")) return;
                await send(`/documents/${id}`, "DELETE"); router.push("/toolkit/drafts");
              }}><Trash2 className="size-4" aria-hidden />Delete</Button>
            </div>
            {dirty && <p className="text-xs text-muted">Save first. Downloads use the saved version.</p>}
            {msg && <p className={msg.ok ? "text-sm text-primary" : "text-sm text-danger"} role={msg.ok ? "status" : "alert"}>{msg.text}</p>}
          </CardContent>
        </Card>
        <div className="space-y-5">
          {!!m.warnings?.length && (
            <Card className="border-warning/40">
              <CardHeader><CardTitle>Check before using</CardTitle></CardHeader>
              <CardContent><ul className="list-disc space-y-1 pl-5 text-sm">{m.warnings.map((w) => <li key={w}>{w}</li>)}</ul></CardContent>
            </Card>
          )}
          <Card>
            <CardHeader><CardTitle>What this draft is built from</CardTitle></CardHeader>
            <CardContent className="space-y-4 text-sm">
              <Chips title="Fill in these placeholders" items={m.placeholders} tone="warning" />
              <Chips title="Skills the job asks for that you have" items={m.matched_skills} tone="success" />
              <Chips title="Asked for, not in your profile (left out)" items={m.missing_skills} />
              {!!m.notes?.length && <ul className="list-disc space-y-1 pl-5 text-muted">{m.notes.map((n) => <li key={n}>{n}</li>)}</ul>}
              <p className="text-xs text-muted">Every sentence about you comes from your profile. Add a missing skill only if it is true, and update your profile so future drafts include it.</p>
            </CardContent>
          </Card>
        </div>
      </div>
    </>
  );
}
