"use client";
import useSWR from "swr";
import { useState } from "react";
import { fetcher } from "@/lib/api";
import type { RecruiterItem } from "@/lib/types";
import { PageHeader } from "@/components/page-header";
import { RecruiterTable } from "@/components/recruiter-table";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";

export default function RecruitersPage() {
  const [q, setQ] = useState("");
  const [applied, setApplied] = useState("");
  const { data, error } = useSWR<{ items: RecruiterItem[]; total: number; note: string }>(
    `/recruiters?page_size=100${applied ? `&q=${encodeURIComponent(applied)}` : ""}`, fetcher);
  return (
    <>
      <PageHeader title="Recruiters" description="Publicly listed hiring contacts, each with its source link." />
      <div className="space-y-4">
        {data && <Card className="p-4 text-sm text-muted">{data.note}</Card>}
        <form onSubmit={(e) => { e.preventDefault(); setApplied(q.trim()); }}>
          <Input aria-label="Search recruiters" className="max-w-sm" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Name, role or organisation" />
        </form>
        {error && <Card className="p-4 text-sm text-danger" role="alert">{(error as Error).message}</Card>}
        {data && data.total === 0 && (
          <Card className="p-8 text-center text-sm text-muted">
            No contacts yet. GreenHire only lists people and inboxes that employers published themselves, such as a contact named in a job posting.
            Most postings don&apos;t name one, so this list grows slowly, and that&apos;s on purpose.
          </Card>
        )}
        {data && data.total > 0 && <Card><RecruiterTable rows={data.items} /></Card>}
      </div>
    </>
  );
}
