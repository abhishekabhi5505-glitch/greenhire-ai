"use client";
import Link from "next/link";
import useSWR from "swr";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Plus, Sparkles } from "lucide-react";
import { fetcher, send } from "@/lib/api";
import type { Profile } from "@/lib/types";
import { PageHeader } from "@/components/page-header";
import { ToolkitTabs } from "@/components/toolkit/toolkit-tabs";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";

export default function ProfilesPage() {
  const router = useRouter();
  const { data: profiles, mutate } = useSWR<Profile[]>("/profiles", fetcher);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function create(path: string, body?: unknown) {
    setBusy(true); setError(null);
    try { const p = await send<Profile>(path, "POST", body); await mutate(); router.push(`/toolkit/profiles/${p.id}`); }
    catch (e) { setError((e as Error).message); setBusy(false); }
  }

  return (
    <>
      <PageHeader title="CV & Career Toolkit" description="Profiles are what jobs get matched against. Keep one per direction you are exploring, for example MRV analyst and ESG analyst."
        actions={<div className="flex flex-wrap gap-2">
          <Button variant="secondary" disabled={busy} onClick={() => create("/profiles/demo")}><Sparkles className="size-4" />Add demo profile</Button>
          <Button disabled={busy} onClick={() => create("/profiles", { label: "New profile" })}><Plus className="size-4" />New profile</Button>
        </div>} />
      <ToolkitTabs />
      {error && <p role="alert" className="mb-4 text-sm text-danger">{error}</p>}
      {profiles?.length === 0 && (
        <Card className="p-8 text-center text-sm text-muted">No profiles yet. <Link className="underline" href="/toolkit">Upload a CV</Link> to build one automatically, start a blank one, or add the demo profile to try things out.</Card>
      )}
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {profiles?.map((p) => (
          <Link key={p.id} href={`/toolkit/profiles/${p.id}`} className="block rounded-xl border border-border bg-surface p-5 hover:border-primary">
            <div className="flex flex-wrap items-center gap-2">
              <h3 className="font-semibold">{p.label}</h3>
              {p.is_default && <Badge tone="success">Default</Badge>}
              {p.is_demo && <Badge tone="info">Demo</Badge>}
            </div>
            <p className="mt-1 text-sm text-muted">{p.headline || p.full_name || "No headline yet"}</p>
            <p className="mt-3 text-xs text-muted">{p.skills.length} skills · {p.experience.length} roles · {p.years_experience ?? "?"} years · {p.location || "No location"}</p>
            {!!p.target_roles.length && <div className="mt-3 flex flex-wrap gap-1.5">{p.target_roles.slice(0, 4).map((r) => <Badge key={r}>{r}</Badge>)}</div>}
          </Link>
        ))}
      </div>
    </>
  );
}
