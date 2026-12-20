"use client";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

interface FormActionsProps {
  submitLabel?: string;
  cancelLabel?: string;
  /** While true the submit button shows a spinner and both buttons are disabled. */
  isSubmitting: boolean;
  onCancel?: () => void;
  /** Disable submit, e.g. when nothing has changed. */
  submitDisabled?: boolean;
  className?: string;
}

/** Submit/cancel row. The submit button is disabled while a submission runs, so it cannot fire twice. */
export function FormActions({
  submitLabel = "Save",
  cancelLabel = "Cancel",
  isSubmitting,
  onCancel,
  submitDisabled = false,
  className,
}: FormActionsProps) {
  return (
    <div className={cn("flex flex-col-reverse gap-2 sm:flex-row sm:justify-end", className)}>
      {onCancel ? (
        <Button variant="outline" onClick={onCancel} disabled={isSubmitting}>
          {cancelLabel}
        </Button>
      ) : null}
      <Button type="submit" loading={isSubmitting} disabled={submitDisabled}>
        {isSubmitting ? "Saving…" : submitLabel}
      </Button>
    </div>
  );
}
