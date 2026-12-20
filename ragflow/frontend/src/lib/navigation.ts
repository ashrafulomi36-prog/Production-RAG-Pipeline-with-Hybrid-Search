import { FileText, GitBranch, LayoutDashboard, Search, type LucideIcon } from "lucide-react";

export interface NavItem {
  label: string;
  href: string;
  icon: LucideIcon;
}

// Chat is reached through "New chat" and the saved-chats list, not a nav link.
export const NAV_ITEMS: NavItem[] = [
  { label: "Dashboard", href: "/dashboard", icon: LayoutDashboard },
  { label: "Documents", href: "/documents", icon: FileText },
  { label: "Search", href: "/search", icon: Search },
  { label: "Pipeline", href: "/pipeline", icon: GitBranch },
];
