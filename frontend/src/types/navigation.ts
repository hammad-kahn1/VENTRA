import type { LucideIcon } from "lucide-react";

export interface NavLink {
  title: string;
  href: string;
  icon?: LucideIcon;
  /** Short line shown in the page header of placeholder screens. */
  description?: string;
}

export interface NavSection {
  /** Stable id used to remember whether the group is expanded. */
  id: string;
  title: string;
  icon: LucideIcon;
  /** A section with one link renders as a single item; with several, as a collapsible group. */
  items: NavLink[];
}

export interface BreadcrumbItem {
  label: string;
  href?: string;
}
