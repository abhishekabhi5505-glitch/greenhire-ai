"use client";
import { SourceRegistry } from "@/components/source-registry";

export default function AdminSourcesPage() {
  return (
    <>
      <p className="mb-4 text-sm text-muted">Every job source GreenHire knows about and its honest connection status. Sources without a permitted API are never scraped.</p>
      <SourceRegistry />
    </>
  );
}
