import { PageHeader } from "@/components/page-header";
import { NotBuiltYet } from "@/components/not-built";

export default function Page() {
  return (
    <>
      <PageHeader title="Discover Jobs" description="Search every connected source with filters and Boolean queries." />
      <NotBuiltYet phase={6} what="Job search, filters and Boolean queries arrive with the job-source integrations." />
    </>
  );
}
