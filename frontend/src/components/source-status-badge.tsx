import { Badge, type Tone } from "@/components/ui/badge";
import type { SourceStatus } from "@/lib/types";

const MAP: Record<SourceStatus, [string, Tone]> = {
  fully_integrated: ["Fully integrated", "success"],
  partially_integrated: ["Partially integrated", "info"],
  awaiting_credentials: ["Awaiting API credentials", "warning"],
  unavailable: ["Unavailable", "neutral"],
  temporarily_failing: ["Temporarily failing", "danger"],
};

export function SourceStatusBadge({ status }: { status: SourceStatus }) {
  const [label, tone] = MAP[status];
  return <Badge tone={tone}>{label}</Badge>;
}
export const SOURCE_STATUS_LABEL = Object.fromEntries(Object.entries(MAP).map(([k, v]) => [k, v[0]]));
