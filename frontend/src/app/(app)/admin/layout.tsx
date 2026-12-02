"use client";
import { AdminTabs } from "@/components/admin/admin-tabs";
import { PageHeader } from "@/components/page-header";
import { Card } from "@/components/ui/card";
import { useUser } from "@/lib/auth";

export default function AdminLayout({ children }: { children: React.ReactNode }) {
  const { user, isLoading } = useUser();
  if (isLoading) return <p className="text-sm text-muted">Loading…</p>;
  if (user?.role !== "admin") return <Card className="p-6 text-sm">You need an admin account to view this page.</Card>;
  return (
    <>
      <PageHeader title="Admin" description="Users, sources, API connections, agent runs and errors. Every change you make here is written to the audit log." />
      <AdminTabs />
      {children}
    </>
  );
}
