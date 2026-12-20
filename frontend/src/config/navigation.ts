import {
  BarChart3,
  Briefcase,
  Calculator,
  FolderKanban,
  LayoutDashboard,
  Landmark,
  Package,
  Settings,
  ShoppingCart,
  Truck,
  Users,
  UsersRound,
} from "lucide-react";

import type { NavLink, NavSection } from "@/types/navigation";

export const navSections: NavSection[] = [
  {
    id: "dashboard",
    title: "Dashboard",
    icon: LayoutDashboard,
    items: [
      {
        title: "Dashboard",
        href: "/dashboard",
        description: "A snapshot of revenue, orders, stock and cash across the business.",
      },
    ],
  },
  {
    id: "crm",
    title: "CRM",
    icon: UsersRound,
    items: [
      {
        title: "CRM",
        href: "/crm",
        description: "Customers, contacts and the relationships behind every deal.",
      },
    ],
  },
  {
    id: "sales",
    title: "Sales",
    icon: ShoppingCart,
    items: [
      {
        title: "Sales",
        href: "/sales",
        description: "Quotations, sales orders and fulfilment.",
      },
    ],
  },
  {
    id: "purchases",
    title: "Purchasing",
    icon: Truck,
    items: [
      {
        title: "Purchasing",
        href: "/purchases",
        description: "Suppliers, purchase orders and goods receipts.",
      },
    ],
  },
  {
    id: "inventory",
    title: "Inventory",
    icon: Package,
    items: [
      {
        title: "Inventory",
        href: "/inventory",
        description: "Products, stock levels and movements.",
      },
    ],
  },
  {
    id: "finance-group",
    title: "Finance",
    icon: Landmark,
    items: [
      {
        title: "Accounting",
        href: "/accounting",
        icon: Calculator,
        description: "Invoices, supplier bills and the general ledger.",
      },
      {
        title: "Finance",
        href: "/finance",
        icon: Landmark,
        description: "Payments, cash position and receivables.",
      },
    ],
  },
  {
    id: "hr",
    title: "HR",
    icon: Users,
    items: [
      {
        title: "HR",
        href: "/hr",
        description: "Employees, departments and time off.",
      },
    ],
  },
  {
    id: "projects",
    title: "Projects",
    icon: FolderKanban,
    items: [
      {
        title: "Projects",
        href: "/projects",
        description: "Projects, milestones and delivery tracking.",
      },
    ],
  },
  {
    id: "insights",
    title: "Reports & Analytics",
    icon: BarChart3,
    items: [
      {
        title: "Reports",
        href: "/reports",
        icon: Briefcase,
        description: "Financial statements and operational reports.",
      },
      {
        title: "Analytics",
        href: "/analytics",
        icon: BarChart3,
        description: "Trends and performance across modules.",
      },
    ],
  },
  {
    id: "settings",
    title: "Settings",
    icon: Settings,
    items: [
      {
        title: "Settings",
        href: "/settings",
        description: "Company profile, users, roles and notification preferences.",
      },
    ],
  },
];

export const allNavLinks: NavLink[] = navSections.flatMap((section) => section.items);

/** Finds the navigation entry whose href matches the start of the given path. */
export function findNavLink(pathname: string): NavLink | undefined {
  return allNavLinks.find(
    (link) => pathname === link.href || pathname.startsWith(`${link.href}/`),
  );
}

export function isActivePath(pathname: string, href: string): boolean {
  return pathname === href || pathname.startsWith(`${href}/`);
}
