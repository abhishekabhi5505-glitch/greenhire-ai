"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { cn } from "@/lib/utils";

export function TabLinks({ tabs }: { tabs: { href: string; label: string }[] }) {
  const path = usePathname();
  return (
    <div className="mb-6 flex gap-1 overflow-x-auto border-b border-border">
      {tabs.map((t) => {
        const active = path === t.href || (t.href !== tabs[0].href && path.startsWith(t.href));
        return (
          <Link key={t.href} href={t.href} className={cn("-mb-px whitespace-nowrap border-b-2 px-3 py-2 text-sm",
            active ? "border-primary font-medium text-primary" : "border-transparent text-muted hover:text-foreground")}>{t.label}</Link>
        );
      })}
    </div>
  );
}
