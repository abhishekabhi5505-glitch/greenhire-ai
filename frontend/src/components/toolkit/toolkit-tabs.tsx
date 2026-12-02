import { TabLinks } from "@/components/ui/tabs";

export function ToolkitTabs() {
  return <TabLinks tabs={[
    { href: "/toolkit", label: "My CVs" }, { href: "/toolkit/profiles", label: "Profiles" },
    { href: "/toolkit/drafts", label: "Drafts" }, { href: "/toolkit/cv-check", label: "CV and ATS check" },
    { href: "/toolkit/roadmap", label: "Roadmap" },
  ]} />;
}
