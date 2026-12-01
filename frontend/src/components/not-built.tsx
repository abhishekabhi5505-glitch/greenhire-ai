import { Hammer } from "lucide-react";
import { Card } from "@/components/ui/card";

/** Honest placeholder for a section whose backend is scheduled for a later build phase. */
export function NotBuiltYet({ phase, what }: { phase: number; what: string }) {
  return (
    <Card className="flex items-start gap-4 p-6">
      <Hammer className="size-5 text-muted mt-0.5" />
      <div>
        <p className="font-medium">Not built yet (Phase {phase})</p>
        <p className="mt-1 text-sm text-muted max-w-xl">{what} No sample data is shown here on purpose: this page will only display real records once the feature is live.</p>
      </div>
    </Card>
  );
}
