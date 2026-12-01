import { PageHeader } from "@/components/page-header";
import { NotBuiltYet } from "@/components/not-built";

export default function Page() {
  return (
    <>
      <PageHeader title="Carbon & CDR Jobs" description="Carbon markets, carbon removal, MRV, biochar and agricultural carbon roles." />
      <NotBuiltYet phase={6} what="Sector classification arrives with the Carbon and Sustainability Specialist agent." />
    </>
  );
}
