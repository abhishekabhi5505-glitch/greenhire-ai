import Link from "next/link";
import { cn } from "@/lib/utils";

export function StatTile({ label, value, hint, href }: { label: string; value: number | undefined; hint?: string; href?: string }) {
  const body = (
    <div className={cn("h-full rounded-xl border border-border bg-surface p-4", href && "transition-colors hover:border-primary/50")}>
      <p className="text-xs text-muted">{label}</p>
      <p className="mt-1 text-2xl font-semibold tabular-nums">{value === undefined ? "–" : value.toLocaleString()}</p>
      {hint && <p className="mt-0.5 text-xs text-muted">{hint}</p>}
    </div>
  );
  return href ? <Link href={href} className="block">{body}</Link> : body;
}
