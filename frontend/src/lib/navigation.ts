import {
  BookOpen,
  Briefcase,
  Compass,
  FileSpreadsheet,
  Globe,
  HardDrive,
  LayoutDashboard,
  Send,
  Users,
  type LucideIcon,
} from "lucide-react";

export interface NavItem {
  to: string;
  label: string;
  icon: LucideIcon;
  description: string;
}

export interface NavGroup {
  label: string;
  items: NavItem[];
}

export const NAV_GROUPS: NavGroup[] = [
  {
    label: "Overview",
    items: [{ to: "/", label: "Dashboard", icon: LayoutDashboard, description: "Pipeline and official results" }],
  },
  {
    label: "Investigation",
    items: [
      { to: "/discovery", label: "Discovery", icon: Compass, description: "Find candidates from text, certificate logs and search" },
      { to: "/candidates", label: "Candidates", icon: Globe, description: "Websites under investigation" },
      { to: "/research", label: "Research", icon: BookOpen, description: "Public sources and research notes" },
    ],
  },
  {
    label: "Competition",
    items: [
      { to: "/cases", label: "Cases", icon: Briefcase, description: "Seed + cluster + claims + dossier per submission" },
      { to: "/submissions", label: "Submissions", icon: Send, description: "Official submissions and statuses" },
    ],
  },
  {
    label: "Workspace",
    items: [
      { to: "/team", label: "Team", icon: Users, description: "Members and assignments" },
      { to: "/reports", label: "Reports", icon: FileSpreadsheet, description: "CSV and Excel exports" },
      { to: "/system", label: "System", icon: HardDrive, description: "Backups, data checks and activity" },
    ],
  },
];