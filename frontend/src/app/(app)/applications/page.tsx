import { PageHeader } from "@/components/page-header";
import { NotBuiltYet } from "@/components/not-built";

export default function Page() {
  return (
    <>
      <PageHeader title="My Applications" description="Kanban tracker from Interested to Offer." />
      <NotBuiltYet phase={9} what="The application tracker is built in Phase 9." />
    </>
  );
}
