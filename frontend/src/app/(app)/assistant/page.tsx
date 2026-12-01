"use client";
import Link from "next/link";
import useSWR from "swr";
import { Fragment, useEffect, useRef, useState } from "react";
import { ExternalLink, RotateCcw, Send } from "lucide-react";
import { ApiError, fetcher, send } from "@/lib/api";
import type { ChatReply, SkillGaps } from "@/lib/types";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Textarea } from "@/components/ui/textarea";

type Msg = { role: "user" | "assistant"; content: string; meta?: ChatReply; error?: boolean };

const SUGGESTIONS = [
  "Find remote carbon jobs open to India",
  "Which MRV or soil carbon roles are open?",
  "What skills am I missing for the jobs here?",
  "Which job sources are connected?",
];

const URL_RE = /(https?:\/\/[^\s)\]>"']+)/g;

function Linkified({ text }: { text: string }) {
  const parts = text.split(URL_RE);
  return (
    <>
      {parts.map((p, i) => (i % 2 === 1
        ? <a key={i} href={p} target="_blank" rel="noopener noreferrer nofollow" className="break-all text-primary underline">{p}</a>
        : <Fragment key={i}>{p}</Fragment>))}
    </>
  );
}

function Reply({ text }: { text: string }) {
  const lines = text.split("\n").filter((l) => l.trim());
  return (
    <div className="space-y-1.5">
      {lines.map((l, i) => l.trimStart().startsWith("- ")
        ? <div key={i} className="flex gap-2"><span aria-hidden className="text-muted">•</span><span><Linkified text={l.trimStart().slice(2)} /></span></div>
        : <p key={i}><Linkified text={l} /></p>)}
    </div>
  );
}

function GapsCard() {
  const { data, error } = useSWR<SkillGaps>("/agents/skill-gaps", fetcher, { shouldRetryOnError: false });
  return (
    <Card>
      <CardHeader><CardTitle>Skill gaps</CardTitle></CardHeader>
      <CardContent className="space-y-3 text-sm">
        {error instanceof ApiError && error.status === 404 && (
          <p className="text-muted">Create a profile first. <Link className="underline" href="/toolkit">Upload a CV</Link> or add the demo profile.</p>
        )}
        {!data && !error && <p className="text-muted">Loading…</p>}
        {data && (
          <>
            <p className="text-muted">{data.note}</p>
            {data.gaps.length > 0 && (
              <ul className="space-y-1.5">
                {data.gaps.slice(0, 8).map((g) => (
                  <li key={g.skill} className="flex items-center justify-between gap-3">
                    <span>{g.skill}</span><span className="text-xs text-muted">{g.jobs} job{g.jobs === 1 ? "" : "s"}</span>
                  </li>
                ))}
              </ul>
            )}
            {data.role_search_suggestions.length > 0 && (
              <div>
                <p className="mb-1.5 text-xs font-medium uppercase tracking-wide text-muted">Searches worth trying</p>
                <div className="flex flex-wrap gap-1.5">{data.role_search_suggestions.slice(0, 6).map((r) => <Badge key={r}>{r}</Badge>)}</div>
                <p className="mt-1.5 text-xs text-muted">Suggested from the sectors in your skills, not from job counts.</p>
              </div>
            )}
          </>
        )}
      </CardContent>
    </Card>
  );
}

export default function AssistantPage() {
  const { data: status } = useSWR<{ ai_configured: boolean; ai_consent: boolean }>("/assistant/status", fetcher);
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => { end.current?.scrollIntoView({ block: "nearest" }); }, [msgs, busy]);

  async function ask(text: string) {
    const q = text.trim();
    if (!q || busy) return;
    const next: Msg[] = [...msgs, { role: "user", content: q }];
    setMsgs(next); setInput(""); setBusy(true);
    try {
      const history = next.filter((m) => !m.error).map(({ role, content }) => ({ role, content }));
      const r = await send<ChatReply>("/assistant/chat", "POST", { messages: history });
      setMsgs([...next, { role: "assistant", content: r.reply, meta: r }]);
    } catch (e) {
      setMsgs([...next, { role: "assistant", content: (e as Error).message, error: true }]);
    } finally { setBusy(false); }
  }

  return (
    <>
      <PageHeader title="AI Career Assistant" description="Ask about jobs, sectors and your profile. Answers come from GreenHire's own data, with links you can check."
        actions={status && (status.ai_configured
          ? <Badge tone="success">AI on: Claude</Badge>
          : <Badge tone="warning">Search mode: no AI key on the server</Badge>)} />
      <div className="grid gap-6 lg:grid-cols-[1fr_300px]">
        <Card className="flex min-h-[520px] flex-col">
          <div className="border-b border-border px-5 py-3 text-xs text-muted">
            {status?.ai_configured
              ? <>Messages you type are sent to Anthropic&apos;s Claude API. {status.ai_consent
                ? "Your profile and tracker can be used in answers because you allowed AI processing."
                : <>Your profile and tracker are not shared, because AI processing is off. <Link className="underline" href="/settings">Change in Settings</Link>.</>}</>
              : "No AI is used. The assistant runs a plain search over GreenHire's data and nothing leaves the server."}
          </div>
          <div className="flex-1 space-y-4 overflow-y-auto p-5" aria-live="polite">
            {msgs.length === 0 && (
              <div className="space-y-3">
                <p className="text-sm text-muted">Try one of these:</p>
                <div className="flex flex-wrap gap-2">
                  {SUGGESTIONS.map((s) => <Button key={s} size="sm" variant="secondary" onClick={() => ask(s)}>{s}</Button>)}
                </div>
              </div>
            )}
            {msgs.map((m, i) => (
              <div key={i} className={m.role === "user" ? "flex justify-end" : "flex justify-start"}>
                <div data-role={m.role} className={`max-w-[85%] rounded-xl px-4 py-3 text-sm ${m.role === "user"
                  ? "bg-primary text-primary-foreground" : m.error ? "bg-danger-soft text-danger" : "border border-border bg-surface-2"}`}>
                  {m.role === "user" ? <p className="whitespace-pre-wrap">{m.content}</p> : <Reply text={m.content} />}
                  {m.meta && m.meta.citations.length > 0 && (
                    <div className="mt-3 space-y-1 border-t border-border pt-2">
                      <p className="text-xs font-medium text-muted">Jobs in this answer</p>
                      {m.meta.citations.map((c) => (
                        <a key={c.job_id} href={c.url} target="_blank" rel="noopener noreferrer nofollow"
                          className="flex items-center gap-1.5 text-xs text-primary hover:underline">
                          <ExternalLink className="size-3 shrink-0" /><span className="truncate">{c.title} at {c.company}</span></a>
                      ))}
                    </div>
                  )}
                  {m.meta && (
                    <p className="mt-2 text-[11px] text-muted">
                      {m.meta.mode === "claude" ? "Answered by Claude" : "Plain search, no AI"}
                      {m.meta.tools_used.length > 0 && ` · looked up: ${[...new Set(m.meta.tools_used)].join(", ").replace(/_/g, " ")}`}
                    </p>
                  )}
                  {m.meta?.warnings.map((w) => <p key={w} className="mt-1 text-[11px] text-warning">{w}</p>)}
                </div>
              </div>
            ))}
            {busy && <p className="text-sm text-muted">Looking that up…</p>}
            <div ref={end} />
          </div>
          <form className="flex items-end gap-2 border-t border-border p-3" onSubmit={(e) => { e.preventDefault(); ask(input); }}>
            <Textarea aria-label="Message" rows={2} className="min-h-0 resize-none" placeholder="Ask about jobs, sectors or your profile"
              value={input} maxLength={4000} onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); ask(input); } }} />
            <div className="flex flex-col gap-2">
              <Button type="submit" aria-label="Send" disabled={busy || !input.trim()}><Send className="size-4" /></Button>
              {msgs.length > 0 && <Button type="button" variant="ghost" size="sm" aria-label="New chat" onClick={() => setMsgs([])}><RotateCcw className="size-4" /></Button>}
            </div>
          </form>
        </Card>
        <div className="space-y-6">
          <GapsCard />
          <Card className="p-5 text-xs text-muted">
            The assistant can&apos;t apply to jobs or contact anyone. Salaries and eligibility are shown only when a posting states them.
          </Card>
        </div>
      </div>
    </>
  );
}
