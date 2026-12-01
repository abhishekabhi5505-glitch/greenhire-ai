import { PageHeader } from "@/components/page-header";
import { NotBuiltYet } from "@/components/not-built";

export default function Page() {
  return (
    <>
      <PageHeader title="ESG & Sustainability" description="ESG reporting, BRSR, CSRD, sustainability consulting and corporate sustainability roles." />
      <NotBuiltYet phase={6} what="Sector classification arrives with the Carbon and Sustainability Specialist agent." />
    </>
  );
}
