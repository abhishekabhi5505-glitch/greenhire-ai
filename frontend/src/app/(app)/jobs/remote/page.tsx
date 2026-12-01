import { PageHeader } from "@/components/page-header";
import { NotBuiltYet } from "@/components/not-built";

export default function Page() {
  return (
    <>
      <PageHeader title="Remote Jobs" description="Worldwide, India-eligible and region-restricted remote roles, clearly labelled." />
      <NotBuiltYet phase={6} what="Remote eligibility classification arrives with the Remote Job Specialist agent." />
    </>
  );
}
