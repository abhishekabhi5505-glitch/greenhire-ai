import { PageHeader } from "@/components/page-header";
import { NotBuiltYet } from "@/components/not-built";

export default function Page() {
  return (
    <>
      <PageHeader title="Notifications" description="Alerts for new matches, follow-ups and discovery runs." />
      <NotBuiltYet phase={10} what="Notifications and scheduling are built in Phase 10." />
    </>
  );
}
