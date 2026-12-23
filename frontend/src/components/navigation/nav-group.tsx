"use client";

import { ChevronDown } from "lucide-react";
import { useId } from "react";

import { isActivePath } from "@/config/navigation";
import { cn } from "@/lib/utils";
import type { NavSection } from "@/types/navigation";

import { NavItem } from "./nav-item";

interface NavGroupProps {
  section: NavSection;
  pathname: string;
  open: boolean;
  onToggle: () => void;
  collapsed?: boolean;
  onNavigate?: () => void;
}

/** A collapsible set of related links, e.g. Finance → Accounting, Finance. */
export function NavGroup({
  section,
  pathname,
  open,
  onToggle,
  collapsed = false,
  onNavigate,
}: NavGroupProps) {
  const listId = useId();
  const hasActiveChild = section.items.some((item) => isActivePath(pathname, item.href, item.exact));
  const Icon = section.icon;

  // In the icon-only sidebar every child shows as its own icon.
  if (collapsed) {
    return (
      <>
        {section.items.map((item) => (
          <li key={item.href}>
            <NavItem
              href={item.href}
              title={item.title}
              icon={item.icon ?? section.icon}
              active={isActivePath(pathname, item.href, item.exact)}
              collapsed
              onNavigate={onNavigate}
            />
          </li>
        ))}
      </>
    );
  }

  const expanded = open;

  return (
    <li>
      <button
        type="button"
        onClick={onToggle}
        aria-expanded={expanded}
        aria-controls={listId}
        className={cn(
          "group flex h-9 w-full items-center gap-3 rounded-md px-3 text-sm font-medium transition-colors",
          "focus-visible:outline-2 focus-visible:outline-offset-0 focus-visible:outline-sidebar-ring",
          hasActiveChild
            ? "text-sidebar-foreground"
            : "text-sidebar-foreground/80 hover:bg-sidebar-hover hover:text-sidebar-foreground",
        )}
      >
        <Icon
          aria-hidden
          className={cn(
            "size-[18px] shrink-0",
            hasActiveChild ? "text-accent" : "text-sidebar-muted group-hover:text-sidebar-foreground",
          )}
        />
        <span className="flex-1 truncate text-left">{section.title}</span>
        <ChevronDown
          aria-hidden
          className={cn(
            "size-4 text-sidebar-muted transition-transform",
            expanded ? "rotate-0" : "-rotate-90",
          )}
        />
      </button>
      <ul id={listId} hidden={!expanded} className="mt-0.5 space-y-0.5">
        {section.items.map((item) => (
          <li key={item.href}>
            <NavItem
              href={item.href}
              title={item.title}
              active={isActivePath(pathname, item.href, item.exact)}
              nested
              onNavigate={onNavigate}
            />
          </li>
        ))}
      </ul>
    </li>
  );
}
