"use client";
import { PageHeader } from "@/components/page-header";
import { SourceRegistry } from "@/components/source-registry";
import { Card } from "@/components/ui/card";
import { useUser } from "@/lib/auth";

export default function AdminPage() {
  const { user } = useUser();
  if (user?.role !== "admin") return <Card className="p-6 text-sm">You need an admin account to view this page.</Card>;
  return (
    <>
      <PageHeader title="Source registry" description="Every job source GreenHire knows about and its honest connection status. Sources without a permitted API are never scraped." />
      <SourceRegistry />
    </>
  );
}
