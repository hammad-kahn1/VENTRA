"use client";

import * as React from "react";

import { toast } from "@/components/ui/sonner";
import { ApiError } from "@/lib/api/client";

/** A plain-language message for any thrown value. */
export function errorMessage(cause: unknown, fallback: string): string {
  return cause instanceof ApiError || cause instanceof Error ? cause.message || fallback : fallback;
}

/**
 * Runs one mutation at a time with busy state and toasts.
 * Resolves to true on success; on failure shows the API's message and resolves to false.
 */
export function useAction() {
  const [busy, setBusy] = React.useState(false);
  const run = React.useCallback(
    async (
      task: () => Promise<unknown>,
      messages: { success?: string; description?: string; error: string },
    ): Promise<boolean> => {
      setBusy(true);
      try {
        await task();
        if (messages.success) toast.success(messages.success, { description: messages.description });
        return true;
      } catch (cause) {
        toast.error(messages.error, { description: errorMessage(cause, "Please try again.") });
        return false;
      } finally {
        setBusy(false);
      }
    },
    [],
  );
  return { busy, run };
}
