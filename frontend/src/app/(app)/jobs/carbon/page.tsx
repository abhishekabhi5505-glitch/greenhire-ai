import { PageHeader } from "@/components/page-header";
import { JobBrowser } from "@/components/jobs/job-browser";

export default function Page() {
  return (
    <>
      <PageHeader title="Carbon & CDR Jobs" description="Carbon markets, carbon removal, MRV, biochar and agricultural carbon roles." />
      <JobBrowser preset={{ categories: ["carbon", "cdr", "mrv", "carbon_accounting", "biochar", "nbs", "agriculture"] }} />
    </>
  );
}
