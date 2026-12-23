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
        description: "Customers, contacts and each customer’s sales history.",
        permissions: ["customers:read"],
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
        description: "Quotations, sales orders, fulfilment and invoicing.",
        permissions: ["quotations:read", "sales_orders:read"],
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
        permissions: ["suppliers:read", "purchase_orders:read", "goods_receipts:read"],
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
        description: "Products, categories, units, stock levels and movements.",
        permissions: ["inventory:read", "products:create", "products:update"],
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
        description: "Customer invoices, supplier bills and payments.",
        permissions: ["invoices:read", "supplier_bills:read", "payments:read", "supplier_payments:read"],
      },
      {
        title: "Finance",
        href: "/finance",
        icon: Landmark,
        description: "Receivables, payables, aging and payment history.",
        permissions: ["payments:read", "supplier_payments:read", "reports:receivables:read", "reports:payables:read"],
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
        description: "Employees, departments and leave requests.",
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
        description: "Projects, tasks and assignments.",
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
        description: "Sales, purchasing, inventory, receivables and payables reports.",
        permissions: ["reports:sales:read", "reports:purchases:read", "reports:inventory:read", "reports:receivables:read", "reports:payables:read"],
      },
      {
        title: "Analytics",
        href: "/analytics",
        icon: BarChart3,
        description: "Sales, purchasing and inventory trends.",
        permissions: ["reports:sales:read", "reports:purchases:read", "reports:inventory:read"],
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

/** Navigation limited to the links an account may open. */
export function visibleNavSections(can: (...codes: string[]) => boolean): NavSection[] {
  return navSections
    .map((section) => ({
      ...section,
      items: section.items.filter((item) => !item.permissions || can(...item.permissions)),
    }))
    .filter((section) => section.items.length > 0);
}

/** Finds the navigation entry whose href matches the start of the given path. */
export function findNavLink(pathname: string): NavLink | undefined {
  return allNavLinks.find(
    (link) => pathname === link.href || pathname.startsWith(`${link.href}/`),
  );
}

export function isActivePath(pathname: string, href: string): boolean {
  return pathname === href || pathname.startsWith(`${href}/`);
}
