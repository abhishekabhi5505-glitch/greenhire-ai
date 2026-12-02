"use client";
import { useRouter } from "next/navigation";
import useSWR from "swr";
import { useState } from "react";
import { FilePenLine } from "lucide-react";
import { fetcher, send } from "@/lib/api";
import type { DocFull, DraftKind } from "@/lib/types";
import { Button } from "@/components/ui/button";

export const DRAFT_KINDS: { kind: DraftKind; label: string }[] = [
  { kind: "tailored_cv", label: "Tailored CV" },
  { kind: "cover_letter", label: "Cover letter" },
  { kind: "recruiter_email", label: "Recruiter email" },
  { kind: "linkedin_note", label: "LinkedIn note" },
  { kind: "interview_prep", label: "Interview prep" },
];

/** Buttons that create a draft for a job (and its tracker card) and open it in the editor. */
export function DraftButtons({ jobId, applicationId }: { jobId?: string | null; applicationId?: string | null }) {
  const router = useRouter();
  const { data: status } = useSWR<{ ai_configured: boolean; ai_consent: boolean }>("/assistant/status", fetcher);
  const [busy, setBusy] = useState<DraftKind | null>(null);
  const [useAi, setUseAi] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  if (!jobId) {
    return <p className="text-sm text-muted">Drafts need a job posting to work from. This card was added by hand, so there is no posting in GreenHire.</p>;
  }
  async function make(kind: DraftKind) {
    setBusy(kind); setErr(null);
    try {
      const d = await send<DocFull>("/toolkit/drafts", "POST", { kind, job_id: jobId, application_id: applicationId ?? undefined, use_ai: useAi });
      router.push(`/toolkit/drafts/${d.id}`);
    } catch (e) { setErr((e as Error).message); setBusy(null); }
  }
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap gap-2">
        {DRAFT_KINDS.map((k) => (
          <Button key={k.kind} size="sm" variant="secondary" disabled={!!busy} onClick={() => make(k.kind)}>
            <FilePenLine className="size-3.5" aria-hidden />{busy === k.kind ? "Drafting…" : k.label}
          </Button>
        ))}
      </div>
      {status?.ai_configured && (
        <label className="flex items-start gap-2 text-xs text-muted">
          <input type="checkbox" className="mt-0.5" checked={useAi} onChange={(e) => setUseAi(e.target.checked)} disabled={!status.ai_consent} />
          <span>Polish the cover letter, email and LinkedIn note with Claude. This sends your profile and the posting to Anthropic.
            {!status.ai_consent && " Turn on AI processing in Settings first."}</span>
        </label>
      )}
      <p className="text-xs text-muted">Drafts use only what is in your profile. Skills you don&apos;t have are listed for you, never written in.</p>
      {err && <p className="text-sm text-danger" role="alert">{err}</p>}
    </div>
  );
}
