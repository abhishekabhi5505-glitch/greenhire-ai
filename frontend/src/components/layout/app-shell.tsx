"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { LogOut, Menu, Sprout, X } from "lucide-react";
import { useEffect, useState } from "react";
import useSWR from "swr";
import { fetcher } from "@/lib/api";
import { logout, useUser } from "@/lib/auth";
import { NAV } from "./nav";
import { ThemeToggle } from "@/components/theme-toggle";
import { cn } from "@/lib/utils";

function NavLinks({ onNavigate, isAdmin }: { onNavigate?: () => void; isAdmin: boolean }) {
  const path = usePathname();
  const { data: unread } = useSWR<{ unread: number }>("/notifications/unread-count", fetcher, { refreshInterval: 60_000 });
  const items = NAV.filter((n) => n.href !== "/admin" || isAdmin);
  // Longest matching prefix wins, so /jobs/remote does not also highlight /jobs
  const active = [...NAV].filter((n) => path === n.href || path.startsWith(n.href + "/"))
    .sort((a, b) => b.href.length - a.href.length)[0]?.href;
  return (
    <nav className="flex flex-col gap-0.5">
      {items.map(({ href, label, icon: Icon }) => (
        <Link key={href} href={href} onClick={onNavigate}
          className={cn("flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition-colors",
            active === href ? "bg-primary-soft text-primary font-medium" : "text-muted hover:bg-surface-2 hover:text-foreground")}>
          <Icon className="size-4 shrink-0" />
          {label}
          {href === "/notifications" && !!unread?.unread && (
            <span className="ml-auto rounded-full bg-primary px-1.5 text-[11px] font-semibold leading-5 text-primary-foreground"
              aria-label={`${unread.unread} unread`}>{unread.unread > 99 ? "99+" : unread.unread}</span>
          )}
        </Link>
      ))}
    </nav>
  );
}

function Brand() {
  return (
    <Link href="/" className="flex items-center gap-2 font-semibold">
      <span className="grid size-7 place-items-center rounded-lg bg-primary text-primary-foreground"><Sprout className="size-4" /></span>
      GreenHire AI
    </Link>
  );
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const [open, setOpen] = useState(false);
  const { user, unauthenticated, error } = useUser();
  const router = useRouter();
  const path = usePathname();
  useEffect(() => {
    if (unauthenticated) router.replace(`/login?next=${encodeURIComponent(path)}`);
  }, [unauthenticated, router, path]);

  if (error) return <div className="grid min-h-dvh place-items-center p-6 text-sm text-danger">Can&apos;t reach the GreenHire server. Check that the backend is running, then reload.</div>;
  if (!user) return <div className="grid min-h-dvh place-items-center text-sm text-muted">Loading…</div>;
  const isAdmin = user.role === "admin";
  return (
    <div className="min-h-dvh lg:grid lg:grid-cols-[248px_1fr]">
      <div className="hidden lg:block border-r border-border bg-surface">
        <aside className="flex flex-col gap-6 px-3 py-4 sticky top-0 h-dvh overflow-y-auto">
          <div className="px-2"><Brand /></div>
          <NavLinks isAdmin={isAdmin} />
        </aside>
      </div>
      {open && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-black/40" onClick={() => setOpen(false)} />
          <aside className="absolute left-0 top-0 h-full w-72 bg-surface p-4 flex flex-col gap-6 overflow-y-auto">
            <div className="flex items-center justify-between"><Brand />
              <button aria-label="Close menu" onClick={() => setOpen(false)}><X className="size-5" /></button></div>
            <NavLinks isAdmin={isAdmin} onNavigate={() => setOpen(false)} />
          </aside>
        </div>
      )}
      <div className="min-w-0">
        <header className="sticky top-0 z-30 flex h-14 items-center justify-between gap-3 border-b border-border bg-background/85 backdrop-blur px-4 lg:px-8">
          <button className="lg:hidden" aria-label="Open menu" onClick={() => setOpen(true)}><Menu className="size-5" /></button>
          <div className="lg:hidden"><Brand /></div>
          <div className="ml-auto flex items-center gap-1">
            <ThemeToggle />
            <Link href="/settings" className="hidden sm:block max-w-[220px] truncate rounded-lg px-2 py-1 text-sm text-muted hover:text-foreground" title={user.email}>{user.full_name || user.email}</Link>
            <button onClick={logout} aria-label="Log out" title="Log out" className="rounded-lg p-2 text-muted hover:bg-surface-2 hover:text-foreground"><LogOut className="size-4" /></button>
          </div>
        </header>
        <main className="px-4 py-6 lg:px-8 max-w-[1400px]">{children}</main>
      </div>
    </div>
  );
}
