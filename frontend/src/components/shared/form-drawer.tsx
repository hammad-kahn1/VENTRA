"use client";

import * as React from "react";

import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";

interface FormDrawerProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  description?: React.ReactNode;
  /** While true the drawer can't be closed, so a save in progress isn't abandoned. */
  busy?: boolean;
  /** The form. Put its buttons in a `FormActions` at the end; they stay pinned to the bottom. */
  children: React.ReactNode;
}

/** Side drawer for create and edit forms, so the list stays in view behind it. */
export function FormDrawer({ open, onOpenChange, title, description, busy = false, children }: FormDrawerProps) {
  return (
    <Sheet open={open} onOpenChange={(next) => (busy && !next ? undefined : onOpenChange(next))}>
      <SheetContent
        side="right"
        className="sm:max-w-lg"
        onEscapeKeyDown={(event) => (busy ? event.preventDefault() : undefined)}
        onPointerDownOutside={(event) => (busy ? event.preventDefault() : undefined)}
      >
        <SheetHeader>
          <SheetTitle>{title}</SheetTitle>
          {description ? (
            <SheetDescription>{description}</SheetDescription>
          ) : (
            <SheetDescription className="sr-only">{title}</SheetDescription>
          )}
        </SheetHeader>
        <div className="flex min-h-0 flex-1 flex-col overflow-y-auto px-6 py-5">{children}</div>
      </SheetContent>
    </Sheet>
  );
}
