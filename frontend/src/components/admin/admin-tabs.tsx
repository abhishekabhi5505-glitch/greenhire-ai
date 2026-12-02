import { TabLinks } from "@/components/ui/tabs";

export function AdminTabs() {
  return <TabLinks tabs={[
    { href: "/admin", label: "Overview" }, { href: "/admin/users", label: "Users" },
    { href: "/admin/sources", label: "Sources" }, { href: "/admin/integrations", label: "API connections" },
    { href: "/admin/runs", label: "Agent runs" }, { href: "/admin/jobs", label: "Jobs and duplicates" },
    { href: "/admin/errors", label: "Errors" }, { href: "/admin/audit", label: "Audit log" },
  ]} />;
}

export const when = (iso: string | null | undefined) =>
  iso ? new Date(iso).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" }) : "Never";

export function bytes(n: number | undefined) {
  if (n === undefined) return "–";
  const units = ["B", "KB", "MB", "GB"];
  let i = 0, v = n;
  while (v >= 1024 && i < units.length - 1) { v /= 1024; i++; }
  return `${v.toFixed(i ? 1 : 0)} ${units[i]}`;
}

export function Pager({ page, total, size, onPage }: { page: number; total: number; size: number; onPage: (p: number) => void }) {
  const pages = Math.max(1, Math.ceil(total / size));
  if (pages <= 1) return null;
  return (
    <div className="mt-4 flex items-center justify-between gap-2 text-sm">
      <button className="rounded-lg border border-border px-3 py-1.5 disabled:opacity-50" disabled={page <= 1} onClick={() => onPage(page - 1)}>Previous</button>
      <span className="text-muted">Page {page} of {pages}</span>
      <button className="rounded-lg border border-border px-3 py-1.5 disabled:opacity-50" disabled={page >= pages} onClick={() => onPage(page + 1)}>Next</button>
    </div>
  );
}
