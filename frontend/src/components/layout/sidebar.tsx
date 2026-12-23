"use client";

import { PanelLeftClose, PanelLeftOpen } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";

import { NavGroup } from "@/components/navigation/nav-group";
import { NavItem } from "@/components/navigation/nav-item";
import { useAuth } from "@/components/shared/auth-provider";
import { Logo } from "@/components/shared/logo";
import { Sheet, SheetContent, SheetDescription, SheetTitle } from "@/components/ui/sheet";
import { isActivePath, visibleNavSections } from "@/config/navigation";
import { cn } from "@/lib/utils";
import { useUiStore } from "@/stores/ui-store";

function SidebarNav({ collapsed, onNavigate }: { collapsed: boolean; onNavigate?: () => void }) {
  const pathname = usePathname();
  const closedGroups = useUiStore((state) => state.closedGroups);
  const toggleGroup = useUiStore((state) => state.toggleGroup);
  const { can } = useAuth();
  const navSections = visibleNavSections(can);

  return (
    <nav aria-label="Main" className="flex-1 overflow-y-auto px-3 py-4">
      <ul className={cn("space-y-0.5", collapsed && "flex flex-col items-center")}>
        {navSections.map((section) => {
          if (section.items.length === 1) {
            const item = section.items[0];
            return (
              <li key={section.id}>
                <NavItem
                  href={item.href}
                  title={item.title}
                  icon={section.icon}
                  active={isActivePath(pathname, item.href, item.exact)}
                  collapsed={collapsed}
                  onNavigate={onNavigate}
                />
              </li>
            );
          }
          return (
            <NavGroup
              key={section.id}
              section={section}
              pathname={pathname}
              open={!closedGroups.includes(section.id)}
              onToggle={() => toggleGroup(section.id)}
              collapsed={collapsed}
              onNavigate={onNavigate}
            />
          );
        })}
      </ul>
    </nav>
  );
}

/** Desktop sidebar (lg and up). Collapses to an icon rail. */
export function Sidebar() {
  const collapsed = useUiStore((state) => state.sidebarCollapsed);
  const toggleSidebar = useUiStore((state) => state.toggleSidebar);
  const ToggleIcon = collapsed ? PanelLeftOpen : PanelLeftClose;

  return (
    <aside
      className={cn(
        "hidden shrink-0 border-r border-sidebar-border bg-sidebar transition-[width] duration-200 lg:block",
        collapsed ? "w-[72px]" : "w-64",
      )}
    >
      <div className="sticky top-0 flex h-dvh flex-col">
      <div
        className={cn(
          "flex h-16 shrink-0 items-center border-b border-sidebar-border",
          collapsed ? "justify-center" : "px-5",
        )}
      >
        <Link
          href="/dashboard"
          className="rounded-md focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-sidebar-ring"
        >
          <Logo compact={collapsed} />
        </Link>
      </div>
      <SidebarNav collapsed={collapsed} />
      <div className={cn("border-t border-sidebar-border p-3", collapsed && "flex justify-center")}>
        <button
          type="button"
          onClick={toggleSidebar}
          aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          className={cn(
            "flex h-9 items-center gap-3 rounded-md text-sm text-sidebar-muted transition-colors hover:bg-sidebar-hover hover:text-sidebar-foreground",
            "focus-visible:outline-2 focus-visible:outline-offset-0 focus-visible:outline-sidebar-ring",
            collapsed ? "w-10 justify-center" : "w-full px-3",
          )}
        >
          <ToggleIcon className="size-[18px]" aria-hidden />
          {collapsed ? null : <span>Collapse</span>}
        </button>
      </div>
      </div>
    </aside>
  );
}

/** Mobile and tablet navigation drawer (below lg). */
export function MobileSidebar() {
  const open = useUiStore((state) => state.mobileNavOpen);
  const setOpen = useUiStore((state) => state.setMobileNavOpen);

  return (
    <Sheet open={open} onOpenChange={setOpen}>
      <SheetContent
        side="left"
        className="border-sidebar-border bg-sidebar text-sidebar-foreground [&>button]:text-sidebar-muted [&>button:hover]:bg-sidebar-hover [&>button:hover]:text-sidebar-foreground"
      >
        <SheetTitle className="sr-only">Navigation</SheetTitle>
        <SheetDescription className="sr-only">Go to a VENTRA module.</SheetDescription>
        <div className="flex h-16 shrink-0 items-center border-b border-sidebar-border px-5">
          <Link href="/dashboard" onClick={() => setOpen(false)} className="rounded-md">
            <Logo />
          </Link>
        </div>
        <SidebarNav collapsed={false} onNavigate={() => setOpen(false)} />
      </SheetContent>
    </Sheet>
  );
}
