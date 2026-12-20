"use client";

import { Toaster as Sonner, toast } from "sonner";

/** App-wide toast host. Call `toast.success(...)`, `toast.error(...)` etc. from anywhere. */
export function Toaster() {
  return (
    <Sonner
      position="bottom-right"
      closeButton
      toastOptions={{
        classNames: {
          toast:
            "!rounded-lg !border !border-border !bg-popover !text-popover-foreground !shadow-overlay !font-sans",
          description: "!text-muted-foreground",
          success: "[&_[data-icon]]:!text-success",
          error: "[&_[data-icon]]:!text-danger",
          warning: "[&_[data-icon]]:!text-warning",
          info: "[&_[data-icon]]:!text-info",
          actionButton: "!bg-primary !text-primary-foreground",
        },
      }}
    />
  );
}

export { toast };
