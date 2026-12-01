import { TabLinks } from "@/components/ui/tabs";

export function ToolkitTabs() {
  return <TabLinks tabs={[{ href: "/toolkit", label: "My CVs" }, { href: "/toolkit/profiles", label: "Profiles" }]} />;
}
