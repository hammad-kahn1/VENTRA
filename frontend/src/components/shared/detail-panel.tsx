"use client";

import * as React from "react";

import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { cn } from "@/lib/utils";

interface DetailPanelProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  description?: React.ReactNode;
  /** Badges or a status shown under the title. */
  meta?: React.ReactNode;
  /** Buttons pinned to the bottom of the panel. */
  footer?: React.ReactNode;
  children: React.ReactNode;
}

/** Slide-over panel for viewing a record without leaving the list. */
export function DetailPanel({
  open,
  onOpenChange,
  title,
  description,
  meta,
  footer,
  children,
}: DetailPanelProps) {
  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent side="right">
        <SheetHeader>
          <SheetTitle>{title}</SheetTitle>
          {description ? (
            <SheetDescription>{description}</SheetDescription>
          ) : (
            <SheetDescription className="sr-only">Record details</SheetDescription>
          )}
          {meta ? <div className="mt-2 flex flex-wrap gap-2">{meta}</div> : null}
        </SheetHeader>
        <div className="flex-1 overflow-y-auto px-6 py-5">{children}</div>
        {footer ? (
          <div className="flex flex-wrap justify-end gap-2 border-t border-border px-6 py-4">{footer}</div>
        ) : null}
      </SheetContent>
    </Sheet>
  );
}

/** Label/value list used inside a DetailPanel or a card. */
export function DetailList({
  items,
  className,
}: {
  items: { label: string; value: React.ReactNode }[];
  className?: string;
}) {
  return (
    <dl className={cn("divide-y divide-border", className)}>
      {items.map((item) => (
        <div key={item.label} className="grid grid-cols-3 gap-4 py-3">
          <dt className="text-sm text-muted-foreground">{item.label}</dt>
          <dd className="col-span-2 text-sm font-medium text-foreground">{item.value}</dd>
        </div>
      ))}
    </dl>
  );
}
