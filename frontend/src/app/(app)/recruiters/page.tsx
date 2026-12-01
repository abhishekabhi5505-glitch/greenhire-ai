import { PageHeader } from "@/components/page-header";
import { NotBuiltYet } from "@/components/not-built";

export default function Page() {
  return (
    <>
      <PageHeader title="Recruiters" description="Publicly listed hiring contacts, each with its source link." />
      <NotBuiltYet phase={8} what="Recruiter discovery is built in Phase 8 and will only show contacts found on public pages." />
    </>
  );
}
