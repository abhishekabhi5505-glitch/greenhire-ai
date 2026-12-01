import { PageHeader } from "@/components/page-header";
import { NotBuiltYet } from "@/components/not-built";

export default function Page() {
  return (
    <>
      <PageHeader title="CV & Career Toolkit" description="CV analysis, ATS checks, tailored CVs, cover letters and interview prep." />
      <NotBuiltYet phase={4} what="CV upload and parsing are built in Phase 4, the generators in Phase 9." />
    </>
  );
}
