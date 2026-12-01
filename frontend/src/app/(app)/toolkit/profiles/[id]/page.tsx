"use client";
import Link from "next/link";
import useSWR, { useSWRConfig } from "swr";
import { use, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { ArrowLeft, Plus, Trash2, X } from "lucide-react";
import { api, ApiError, fetcher, send } from "@/lib/api";
import type { EducationItem, ExperienceItem, Profile } from "@/lib/types";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";

type Draft = {
  label: string; full_name: string; headline: string; summary: string; location: string; country_code: string;
  years_experience: string; target_roles: string; tools: string; interests: string; achievements: string;
  education: EducationItem[]; experience: ExperienceItem[]; skills: string[];
};

const lines = (s: string) => s.split("\n").map((x) => x.trim()).filter(Boolean);
const orNull = (s: string) => (s.trim() ? s.trim() : null);

function toDraft(p: Profile): Draft {
  return {
    label: p.label, full_name: p.full_name ?? "", headline: p.headline ?? "", summary: p.summary ?? "", location: p.location ?? "",
    country_code: p.country_code ?? "", years_experience: p.years_experience?.toString() ?? "",
    target_roles: p.target_roles.join("\n"), tools: p.tools.join("\n"), interests: p.interests.join("\n"), achievements: p.achievements.join("\n"),
    education: p.education, experience: p.experience, skills: p.skills.map((s) => s.name),
  };
}

function Field({ id, label, children, hint }: { id: string; label: string; children: React.ReactNode; hint?: string }) {
  return <div className="space-y-1.5"><Label htmlFor={id}>{label}</Label>{children}{hint && <p className="text-xs text-muted">{hint}</p>}</div>;
}

export default function ProfileEditor({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const router = useRouter();
  const { mutate: mutateKey } = useSWRConfig();
  const { data: profile, error, mutate } = useSWR<Profile>(`/profiles/${id}`, fetcher);
  const [d, setD] = useState<Draft | null>(null);
  const [newSkill, setNewSkill] = useState("");
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => { if (profile && !d) setD(toDraft(profile)); }, [profile, d]);

  if (error instanceof ApiError && error.status === 404) return <Card className="p-8 text-sm">Profile not found. <Link className="underline" href="/toolkit/profiles">Back to profiles</Link></Card>;
  if (!profile || !d) return <Card className="p-5 text-sm text-muted">Loading…</Card>;
  const set = <K extends keyof Draft>(k: K, v: Draft[K]) => setD({ ...d, [k]: v });
  const skillMeta = Object.fromEntries(profile.skills.map((s) => [s.name.toLowerCase(), s]));

  async function save(extra: Record<string, unknown> = {}) {
    if (!d) return;
    setBusy(true); setMsg(null);
    try {
      const years = d.years_experience.trim() === "" ? null : Number(d.years_experience);
      const updated = await send<Profile>(`/profiles/${id}`, "PATCH", {
        label: d.label.trim() || "Profile", full_name: orNull(d.full_name), headline: orNull(d.headline), summary: orNull(d.summary),
        location: orNull(d.location), country_code: orNull(d.country_code.toUpperCase()), years_experience: years,
        target_roles: lines(d.target_roles), tools: lines(d.tools), interests: lines(d.interests), achievements: lines(d.achievements),
        education: d.education.filter((e) => e.degree.trim()),
        experience: d.experience.map((e) => ({ ...e, highlights: e.highlights.filter(Boolean) })),
        skills: d.skills.map((name) => ({ name })), ...extra,
      });
      await mutate(updated, false); await mutateKey("/profiles"); setD(toDraft(updated)); setMsg({ ok: true, text: "Saved" });
    } catch (e) { setMsg({ ok: false, text: (e as Error).message }); }
    finally { setBusy(false); }
  }

  async function remove() {
    if (!window.confirm(`Delete the profile "${profile!.label}"? This cannot be undone.`)) return;
    try {
      await api(`/profiles/${id}`, { method: "DELETE" });
      await mutateKey("/profiles", (list?: Profile[]) => list?.filter((x) => x.id !== id), { revalidate: true });
      router.push("/toolkit/profiles");
    }
    catch (e) { setMsg({ ok: false, text: (e as Error).message }); }
  }

  function addSkill() {
    const s = newSkill.trim();
    if (s && !d!.skills.some((x) => x.toLowerCase() === s.toLowerCase())) set("skills", [...d!.skills, s]);
    setNewSkill("");
  }

  const updEdu = (i: number, patch: Partial<EducationItem>) => set("education", d.education.map((e, j) => (j === i ? { ...e, ...patch } : e)));
  const updExp = (i: number, patch: Partial<ExperienceItem>) => set("experience", d.experience.map((e, j) => (j === i ? { ...e, ...patch } : e)));

  return (
    <>
      <Link href="/toolkit/profiles" className="mb-3 inline-flex items-center gap-1 text-sm text-muted hover:text-foreground"><ArrowLeft className="size-4" />All profiles</Link>
      <PageHeader title={profile.label} description={profile.is_demo ? "Demo profile built from the sample data. Edit anything, it is yours now." : "Everything here is used for matching. Edit freely."}
        actions={<div className="flex flex-wrap items-center gap-2">
          {profile.is_default ? <Badge tone="success">Default profile</Badge>
            : <Button variant="secondary" size="sm" disabled={busy} onClick={() => save({ is_default: true })}>Make default</Button>}
          <Button variant="danger" size="sm" onClick={remove}><Trash2 className="size-4" />Delete</Button>
        </div>} />

      <div className="space-y-6">
        <Card>
          <CardHeader><CardTitle>Basics</CardTitle></CardHeader>
          <CardContent className="grid gap-4 sm:grid-cols-2">
            <Field id="label" label="Profile name"><Input id="label" value={d.label} maxLength={120} onChange={(e) => set("label", e.target.value)} /></Field>
            <Field id="full_name" label="Full name"><Input id="full_name" value={d.full_name} maxLength={200} onChange={(e) => set("full_name", e.target.value)} /></Field>
            <div className="sm:col-span-2"><Field id="headline" label="Headline"><Input id="headline" value={d.headline} maxLength={300} onChange={(e) => set("headline", e.target.value)} /></Field></div>
            <div className="sm:col-span-2"><Field id="summary" label="Summary"><Textarea id="summary" value={d.summary} maxLength={5000} onChange={(e) => set("summary", e.target.value)} /></Field></div>
            <Field id="location" label="Location"><Input id="location" value={d.location} maxLength={200} onChange={(e) => set("location", e.target.value)} /></Field>
            <div className="grid grid-cols-2 gap-4">
              <Field id="cc" label="Country code" hint="Two letters, e.g. IN"><Input id="cc" value={d.country_code} maxLength={2} onChange={(e) => set("country_code", e.target.value.toUpperCase())} /></Field>
              <Field id="years" label="Years of experience"><Input id="years" type="number" min={0} max={60} step={0.5} value={d.years_experience} onChange={(e) => set("years_experience", e.target.value)} /></Field>
            </div>
            <div className="sm:col-span-2"><Field id="roles" label="Target roles" hint="One per line"><Textarea id="roles" value={d.target_roles} onChange={(e) => set("target_roles", e.target.value)} /></Field></div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader><CardTitle>Skills ({d.skills.length})</CardTitle></CardHeader>
          <CardContent className="space-y-3">
            <div className="flex flex-wrap gap-1.5">
              {d.skills.map((s) => {
                const meta = skillMeta[s.toLowerCase()];
                return (
                  <span key={s} title={meta?.evidence ? `From CV: ${meta.evidence}` : meta ? `Source: ${meta.source}` : "Added now"}
                    className="inline-flex items-center gap-1 rounded-full bg-primary-soft py-0.5 pl-2.5 pr-1 text-xs font-medium text-primary">
                    {s}<button aria-label={`Remove ${s}`} className="rounded-full p-0.5 hover:bg-primary/15" onClick={() => set("skills", d.skills.filter((x) => x !== s))}><X className="size-3" /></button>
                  </span>
                );
              })}
              {!d.skills.length && <span className="text-sm text-muted">No skills yet.</span>}
            </div>
            <div className="flex max-w-md gap-2">
              <Input aria-label="New skill" placeholder="Add a skill, e.g. Verra VCS" value={newSkill} maxLength={120}
                onChange={(e) => setNewSkill(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); addSkill(); } }} />
              <Button variant="secondary" onClick={addSkill}>Add</Button>
            </div>
            <p className="text-xs text-muted">Known climate and ESG terms are grouped automatically (standards, methods, tools). Hover a skill to see where it came from.</p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader><CardTitle>Experience</CardTitle>
            <Button size="sm" variant="secondary" onClick={() => set("experience", [...d.experience, { title: "", organization: "", highlights: [] }])}><Plus className="size-4" />Add role</Button></CardHeader>
          <CardContent className="space-y-4">
            {!d.experience.length && <p className="text-sm text-muted">No roles yet.</p>}
            {d.experience.map((e, i) => (
              <div key={i} className="grid gap-3 rounded-lg border border-border p-4 sm:grid-cols-2">
                <Input aria-label="Job title" placeholder="Job title" value={e.title ?? ""} onChange={(ev) => updExp(i, { title: ev.target.value })} />
                <Input aria-label="Organization" placeholder="Organization" value={e.organization ?? ""} onChange={(ev) => updExp(i, { organization: ev.target.value })} />
                <Input aria-label="Project" placeholder="Project (optional)" value={e.project ?? ""} onChange={(ev) => updExp(i, { project: ev.target.value })} />
                <Input aria-label="Location" placeholder="Location" value={e.location ?? ""} onChange={(ev) => updExp(i, { location: ev.target.value })} />
                <Input aria-label="Start" placeholder="Start date, e.g. 2023-06" maxLength={10} value={e.start ?? ""} onChange={(ev) => updExp(i, { start: ev.target.value })} />
                <div className="flex items-center gap-3">
                  <Input aria-label="End" placeholder="End date" maxLength={10} disabled={e.current} value={e.end ?? ""} onChange={(ev) => updExp(i, { end: ev.target.value })} />
                  <label className="flex shrink-0 items-center gap-2 text-sm"><input type="checkbox" className="size-4 accent-[var(--primary)]" checked={!!e.current} onChange={(ev) => updExp(i, { current: ev.target.checked, end: ev.target.checked ? null : e.end })} />Current</label>
                </div>
                <Textarea aria-label="Highlights" className="sm:col-span-2" placeholder="Highlights, one per line" value={e.highlights.join("\n")}
                  onChange={(ev) => updExp(i, { highlights: ev.target.value.split("\n") })} />
                <div className="sm:col-span-2"><Button size="sm" variant="ghost" onClick={() => set("experience", d.experience.filter((_, j) => j !== i))}><Trash2 className="size-4" />Remove role</Button></div>
              </div>
            ))}
          </CardContent>
        </Card>

        <Card>
          <CardHeader><CardTitle>Education</CardTitle>
            <Button size="sm" variant="secondary" onClick={() => set("education", [...d.education, { degree: "", institution: "", status: "completed" }])}><Plus className="size-4" />Add</Button></CardHeader>
          <CardContent className="space-y-3">
            {!d.education.length && <p className="text-sm text-muted">No education yet.</p>}
            {d.education.map((e, i) => (
              <div key={i} className="grid gap-3 rounded-lg border border-border p-4 sm:grid-cols-[1fr_1fr_140px_100px_auto]">
                <Input aria-label="Degree" placeholder="Degree" value={e.degree} onChange={(ev) => updEdu(i, { degree: ev.target.value })} />
                <Input aria-label="Institution" placeholder="Institution" value={e.institution ?? ""} onChange={(ev) => updEdu(i, { institution: ev.target.value })} />
                <select aria-label="Status" value={e.status ?? "completed"} onChange={(ev) => updEdu(i, { status: ev.target.value as EducationItem["status"] })}
                  className="h-10 rounded-lg border border-border bg-surface px-2 text-sm"><option value="completed">Completed</option><option value="in_progress">In progress</option></select>
                <Input aria-label="Year" placeholder="Year" maxLength={20} value={e.year ?? ""} onChange={(ev) => updEdu(i, { year: ev.target.value })} />
                <Button size="sm" variant="ghost" aria-label="Remove education" onClick={() => set("education", d.education.filter((_, j) => j !== i))}><Trash2 className="size-4" /></Button>
              </div>
            ))}
          </CardContent>
        </Card>

        <Card>
          <CardHeader><CardTitle>Tools, achievements and interests</CardTitle></CardHeader>
          <CardContent className="grid gap-4 md:grid-cols-3">
            <Field id="tools" label="Tools" hint="One per line"><Textarea id="tools" value={d.tools} onChange={(e) => set("tools", e.target.value)} /></Field>
            <Field id="ach" label="Achievements" hint="One per line"><Textarea id="ach" value={d.achievements} onChange={(e) => set("achievements", e.target.value)} /></Field>
            <Field id="int" label="Interests" hint="Not used as skills for matching"><Textarea id="int" value={d.interests} onChange={(e) => set("interests", e.target.value)} /></Field>
          </CardContent>
        </Card>
      </div>

      <div className="sticky bottom-0 z-10 -mx-4 mt-6 flex items-center gap-3 border-t border-border bg-background/95 px-4 py-3 backdrop-blur sm:mx-0 sm:rounded-xl sm:border">
        <Button disabled={busy} onClick={() => save()}>{busy ? "Saving…" : "Save profile"}</Button>
        <Button variant="ghost" disabled={busy} onClick={() => { setD(toDraft(profile)); setMsg(null); }}>Discard changes</Button>
        {msg && <span role="status" className={msg.ok ? "text-sm text-primary" : "text-sm text-danger"}>{msg.text}</span>}
      </div>
    </>
  );
}
