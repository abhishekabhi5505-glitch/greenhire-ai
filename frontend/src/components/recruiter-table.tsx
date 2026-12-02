import Link from "next/link";
import { ExternalLink } from "lucide-react";
import type { RecruiterItem } from "@/lib/types";
import { Badge } from "@/components/ui/badge";

export function RecruiterTable({ rows, showCompany = true }: { rows: RecruiterItem[]; showCompany?: boolean }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead className="border-b border-border text-left text-xs text-muted">
          <tr><th className="px-4 py-3 font-medium">Contact</th>{showCompany && <th className="px-4 py-3 font-medium">Organisation</th>}
            <th className="px-4 py-3 font-medium">Email</th><th className="px-4 py-3 font-medium">Source</th></tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.id} className="border-b border-border align-top last:border-0">
              <td className="px-4 py-3">
                <div className="font-medium">{r.name}</div>
                <div className="text-xs text-muted">{r.designation ?? "Role not stated"}</div>
                {r.linkedin_url && <a className="text-xs text-primary underline" href={r.linkedin_url} target="_blank" rel="noopener noreferrer nofollow">LinkedIn (from the same page)</a>}
              </td>
              {showCompany && <td className="px-4 py-3">{r.company ? <Link className="hover:text-primary" href={`/companies/${r.company.id}`}>{r.company.name}</Link> : "Not stated"}</td>}
              <td className="px-4 py-3 break-all">{r.work_email ?? "Not listed"}</td>
              <td className="px-4 py-3 text-xs">
                <Badge tone={r.verification === "verified_public" ? "success" : "warning"}>{r.verification === "verified_public" ? "Seen on a public page" : "Unverified"}</Badge>
                <a className="mt-1 flex items-center gap-1 text-primary underline" href={r.source_url} target="_blank" rel="noopener noreferrer nofollow">View source<ExternalLink className="size-3" /></a>
                {r.notes && <p className="mt-1 text-muted">{r.notes}</p>}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
