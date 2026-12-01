import { PageHeader } from "@/components/page-header";
import { JobBrowser } from "@/components/jobs/job-browser";

export default function Page() {
  return (
    <>
      <PageHeader title="ESG & Sustainability" description="ESG reporting, BRSR, CSRD, sustainability consulting and corporate sustainability roles." />
      <JobBrowser preset={{ categories: ["esg", "sustainability", "climate_finance", "consulting", "supply_chain", "lca"] }} />
    </>
  );
}
