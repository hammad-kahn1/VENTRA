"use client";

import type { LucideIcon } from "lucide-react";
import * as React from "react";

import { Tabs as TabsRoot, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";

export interface TabItem {
  value: string;
  label: string;
  icon?: LucideIcon;
  /** Optional count shown after the label, e.g. open items. */
  count?: number;
  content: React.ReactNode;
}

interface TabsProps {
  items: TabItem[];
  value?: string;
  defaultValue?: string;
  onValueChange?: (value: string) => void;
  /** Accessible name for the tab list. */
  label: string;
  className?: string;
}

/** Section tabs: keyboard-navigable with arrow keys, scrolls horizontally on small screens. */
export function Tabs({ items, value, defaultValue, onValueChange, label, className }: TabsProps) {
  return (
    <TabsRoot
      value={value}
      defaultValue={defaultValue ?? items[0]?.value}
      onValueChange={onValueChange}
      className={className}
    >
      <TabsList aria-label={label}>
        {items.map((item) => (
          <TabsTrigger key={item.value} value={item.value}>
            {item.icon ? <item.icon aria-hidden /> : null}
            {item.label}
            {item.count !== undefined ? (
              <span className="rounded-full bg-neutral-soft px-1.5 py-px text-xs font-medium text-neutral">
                {item.count}
              </span>
            ) : null}
          </TabsTrigger>
        ))}
      </TabsList>
      {items.map((item) => (
        <TabsContent key={item.value} value={item.value}>
          {item.content}
        </TabsContent>
      ))}
    </TabsRoot>
  );
}
