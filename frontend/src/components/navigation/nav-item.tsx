"use client";

import type { LucideIcon } from "lucide-react";
import Link from "next/link";

import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";

interface NavItemProps {
  href: string;
  title: string;
  icon?: LucideIcon;
  active: boolean;
  /** Icon-only rendering for the collapsed sidebar; the title moves to a tooltip. */
  collapsed?: boolean;
  /** Indented child of a NavGroup. */
  nested?: boolean;
  onNavigate?: () => void;
}

export function NavItem({
  href,
  title,
  icon: Icon,
  active,
  collapsed = false,
  nested = false,
  onNavigate,
}: NavItemProps) {
  const link = (
    <Link
      href={href}
      onClick={onNavigate}
      aria-current={active ? "page" : undefined}
      aria-label={collapsed ? title : undefined}
      className={cn(
        "group relative flex h-9 items-center gap-3 rounded-md text-sm font-medium transition-colors",
        "focus-visible:outline-2 focus-visible:outline-offset-0 focus-visible:outline-sidebar-ring",
        collapsed ? "w-10 justify-center" : "px-3",
        nested && !collapsed && "pl-10 font-normal",
        active
          ? "bg-sidebar-active text-sidebar-active-foreground"
          : "text-sidebar-foreground/80 hover:bg-sidebar-hover hover:text-sidebar-foreground",
      )}
    >
      {active ? (
        <span
          aria-hidden
          className="absolute inset-y-1.5 left-0 w-[3px] rounded-r-full bg-accent"
        />
      ) : null}
      {Icon && !(nested && !collapsed) ? (
        <Icon
          aria-hidden
          className={cn(
            "size-[18px] shrink-0",
            active ? "text-accent" : "text-sidebar-muted group-hover:text-sidebar-foreground",
          )}
        />
      ) : null}
      {collapsed ? null : <span className="truncate">{title}</span>}
    </Link>
  );

  if (!collapsed) return link;
  return (
    <Tooltip>
      <TooltipTrigger asChild>{link}</TooltipTrigger>
      <TooltipContent side="right">{title}</TooltipContent>
    </Tooltip>
  );
}
