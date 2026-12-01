import { PageHeader } from "@/components/page-header";
import { NotBuiltYet } from "@/components/not-built";

export default function Page() {
  return (
    <>
      <PageHeader title="Settings" description="Profile, matching weights, alerts and privacy controls." />
      <NotBuiltYet phase={3} what="Account settings arrive with authentication in Phase 3." />
    </>
  );
}
