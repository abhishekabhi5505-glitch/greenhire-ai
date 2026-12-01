import { PageHeader } from "@/components/page-header";
import { JobBrowser } from "@/components/jobs/job-browser";

export default function Page() {
  return (
    <>
      <PageHeader title="Discover Jobs" description="Search every connected source with filters and Boolean queries." />
      <JobBrowser />
    </>
  );
}
