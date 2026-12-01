import {
  Bell, Bot, Briefcase, Building2, FileText, Globe2, Kanban, LayoutDashboard, Leaf, Settings, ShieldCheck, UserSearch, Wind,
} from "lucide-react";

export const NAV = [
  { href: "/overview", label: "Overview", icon: LayoutDashboard },
  { href: "/jobs", label: "Discover Jobs", icon: Briefcase },
  { href: "/jobs/remote", label: "Remote Jobs", icon: Globe2 },
  { href: "/jobs/carbon", label: "Carbon & CDR Jobs", icon: Wind },
  { href: "/jobs/esg", label: "ESG & Sustainability", icon: Leaf },
  { href: "/companies", label: "Companies", icon: Building2 },
  { href: "/recruiters", label: "Recruiters", icon: UserSearch },
  { href: "/applications", label: "My Applications", icon: Kanban },
  { href: "/toolkit", label: "CV & Career Toolkit", icon: FileText },
  { href: "/assistant", label: "AI Career Assistant", icon: Bot },
  { href: "/notifications", label: "Notifications", icon: Bell },
  { href: "/settings", label: "Settings", icon: Settings },
  { href: "/admin", label: "Admin", icon: ShieldCheck },
] as const;
