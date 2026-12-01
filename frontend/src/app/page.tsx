"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { BadgeCheck, FileSearch, Globe2, Search, ShieldCheck, Sprout, Target } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { ThemeToggle } from "@/components/theme-toggle";

const FEATURES = [
  { icon: Globe2, title: "Global, with honest remote labels", body: "Separates remote roles open to India from roles restricted to one country, and says when it can't tell." },
  { icon: BadgeCheck, title: "Verified listings", body: "Every job links to its original source and shows when it was last checked. Expired roles are flagged, not hidden." },
  { icon: Target, title: "Transparent CV matching", body: "A 0 to 100 score you can unpack: matching skills, missing skills, location fit and how to close the gaps." },
  { icon: FileSearch, title: "Built for climate careers", body: "Understands VM0042, ALM, dMRV, BRSR, CSRD, SBTi and the rest, even when a posting never says sustainability." },
  { icon: ShieldCheck, title: "Nothing sent without you", body: "No application, email or message goes out without your explicit go ahead. Your CV stays yours." },
];

const STEPS = ["Upload your CV and set your preferences", "GreenHire searches connected job sources on your schedule",
  "Each listing is verified, de-duplicated and scored against your profile", "Track applications and generate tailored documents"];

export default function Landing() {
  const router = useRouter();
  const [q, setQ] = useState("");
  return (
    <div className="min-h-dvh">
      <header className="mx-auto flex max-w-6xl items-center justify-between px-4 py-4">
        <div className="flex items-center gap-2 font-semibold">
          <span className="grid size-7 place-items-center rounded-lg bg-primary text-primary-foreground"><Sprout className="size-4" /></span>GreenHire AI
        </div>
        <div className="flex items-center gap-2"><ThemeToggle />
          <Link href="/login"><Button variant="ghost" size="sm">Log in</Button></Link>
          <Link href="/register"><Button size="sm">Sign up</Button></Link></div>
      </header>
      <section className="mx-auto max-w-3xl px-4 pt-16 pb-12 text-center">
        <h1 className="text-4xl font-semibold tracking-tight sm:text-5xl">Climate and sustainability jobs, verified and matched to you</h1>
        <p className="mx-auto mt-4 max-w-xl text-muted">GreenHire searches job boards, employer career pages and development organisations for carbon, ESG and climate roles, then tells you which ones fit your CV and why.</p>
        <form className="mx-auto mt-8 flex max-w-xl gap-2" onSubmit={(e) => { e.preventDefault(); router.push(`/jobs?q=${encodeURIComponent(q)}`); }}>
          <div className="relative flex-1"><Search className="absolute left-3 top-3 size-4 text-muted" />
            <Input className="pl-9" placeholder='e.g. ("Carbon Analyst" OR "MRV Analyst") AND Remote' value={q} onChange={(e) => setQ(e.target.value)} /></div>
          <Button type="submit">Search</Button>
        </form>
      </section>
      <section className="mx-auto grid max-w-6xl gap-4 px-4 pb-16 sm:grid-cols-2 lg:grid-cols-3">
        {FEATURES.map(({ icon: Icon, title, body }) => (
          <div key={title} className="rounded-xl border border-border bg-surface p-5">
            <Icon className="size-5 text-primary" /><h3 className="mt-3 font-medium">{title}</h3><p className="mt-1 text-sm text-muted">{body}</p>
          </div>
        ))}
      </section>
      <section className="border-t border-border bg-surface">
        <div className="mx-auto max-w-6xl px-4 py-14">
          <h2 className="text-2xl font-semibold">How it works</h2>
          <ol className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {STEPS.map((s, i) => (
              <li key={s} className="rounded-xl border border-border p-5"><span className="text-sm font-semibold text-primary">Step {i + 1}</span><p className="mt-2 text-sm">{s}</p></li>
            ))}
          </ol>
        </div>
      </section>
      <footer className="mx-auto max-w-6xl px-4 py-8 text-xs text-muted">Every listing links to its original source. GreenHire never invents vacancies, salaries or contacts.</footer>
    </div>
  );
}
