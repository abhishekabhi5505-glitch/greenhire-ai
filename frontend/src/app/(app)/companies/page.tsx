import { PageHeader } from "@/components/page-header";
import { NotBuiltYet } from "@/components/not-built";

export default function Page() {
  return (
    <>
      <PageHeader title="Companies" description="Climate employers, NGOs and development organisations, including potential employers with no current vacancies." />
      <NotBuiltYet phase={8} what="The company intelligence database is built in Phase 8." />
    </>
  );
}
