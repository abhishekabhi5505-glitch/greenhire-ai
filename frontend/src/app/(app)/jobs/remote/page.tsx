import { PageHeader } from "@/components/page-header";
import { JobBrowser } from "@/components/jobs/job-browser";

export default function Page() {
  return (
    <>
      <PageHeader title="Remote Jobs" description="Worldwide, India-eligible and region-restricted remote roles, clearly labelled." />
      <JobBrowser preset={{ arrangement: "remote" }} />
    </>
  );
}
