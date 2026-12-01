"use client";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { mutate } from "swr";
import type { User } from "@/lib/types";
import { Sprout } from "lucide-react";
import { send } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

export function AuthForm({ mode }: { mode: "login" | "register" }) {
  const router = useRouter();
  const params = useSearchParams();
  const next = params.get("next");
  const safeNext = next && next.startsWith("/") && !next.startsWith("//") ? next : "/overview";
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    const f = new FormData(e.currentTarget);
    try {
      const res = await send<{ user: User }>(`/auth/${mode}`, "POST", {
        email: f.get("email"), password: f.get("password"),
        ...(mode === "register" ? { full_name: f.get("full_name") || null } : {}),
      });
      await mutate("/auth/me", res.user, { revalidate: false });
      router.replace(safeNext);
      router.refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong");
      setBusy(false);
    }
  }

  const isLogin = mode === "login";
  return (
    <div className="grid min-h-dvh place-items-center px-4 py-10">
      <div className="w-full max-w-sm">
        <Link href="/" className="mb-6 flex items-center justify-center gap-2 font-semibold">
          <span className="grid size-7 place-items-center rounded-lg bg-primary text-primary-foreground"><Sprout className="size-4" /></span>GreenHire AI
        </Link>
        <Card className="p-6">
          <h1 className="text-lg font-semibold">{isLogin ? "Log in" : "Create your account"}</h1>
          <form onSubmit={onSubmit} className="mt-5 space-y-4">
            {!isLogin && (
              <div className="space-y-1.5"><Label htmlFor="full_name">Full name</Label>
                <Input id="full_name" name="full_name" autoComplete="name" maxLength={200} /></div>
            )}
            <div className="space-y-1.5"><Label htmlFor="email">Email</Label>
              <Input id="email" name="email" type="email" autoComplete="email" required /></div>
            <div className="space-y-1.5"><Label htmlFor="password">Password</Label>
              <Input id="password" name="password" type="password" required minLength={isLogin ? 1 : 10}
                autoComplete={isLogin ? "current-password" : "new-password"} />
              {!isLogin && <p className="text-xs text-muted">At least 10 characters, mixing letters with numbers or symbols.</p>}
            </div>
            {error && <p role="alert" className="rounded-lg bg-danger-soft px-3 py-2 text-sm text-danger">{error}</p>}
            <Button type="submit" className="w-full" disabled={busy}>{busy ? "Please wait…" : isLogin ? "Log in" : "Create account"}</Button>
          </form>
          <p className="mt-5 text-center text-sm text-muted">
            {isLogin ? "New to GreenHire? " : "Already have an account? "}
            <Link href={`${isLogin ? "/register" : "/login"}${next ? `?next=${encodeURIComponent(next)}` : ""}`} className="text-primary font-medium">
              {isLogin ? "Create an account" : "Log in"}</Link>
          </p>
        </Card>
      </div>
    </div>
  );
}
