import { PageHeader } from "@/components/page-header";
import { SourceRegistry } from "@/components/source-registry";

export default function AdminPage() {
  return (
    <>
      <PageHeader title="Source registry" description="Every job source GreenHire knows about and its honest connection status. Sources without a permitted API are never scraped." />
      <SourceRegistry />
    </>
  );
}
