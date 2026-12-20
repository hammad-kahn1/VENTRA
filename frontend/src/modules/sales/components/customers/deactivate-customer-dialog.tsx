"use client";

import { ConfirmDialog } from "@/components/shared/confirm-dialog";
import { toast } from "@/components/ui/sonner";
import { errorMessage } from "@/lib/api";

import { useDeactivateCustomer } from "../../api";
import type { Customer } from "../../types";

interface DeactivateCustomerDialogProps {
  /** One customer, or several from a bulk action. */
  customers: Customer[];
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onDone?: () => void;
}

export function DeactivateCustomerDialog({ customers, open, onOpenChange, onDone }: DeactivateCustomerDialogProps) {
  const deactivate = useDeactivateCustomer();
  const single = customers.length === 1 ? customers[0] : undefined;

  async function handleConfirm() {
    const results = await Promise.allSettled(customers.map((customer) => deactivate.mutateAsync(customer.id)));
    const failed = results.filter((result) => result.status === "rejected");
    const succeeded = results.length - failed.length;
    if (succeeded > 0) {
      toast.success(single ? "Customer deactivated" : `${succeeded} customers deactivated`, {
        description: single?.name,
      });
      onDone?.();
    }
    if (failed.length > 0) {
      const reason = (failed[0] as PromiseRejectedResult).reason;
      toast.error(
        single ? "The customer wasn't deactivated" : `${failed.length} customers weren't deactivated`,
        { description: errorMessage(reason) },
      );
      if (succeeded === 0) throw reason; // keep the dialog open so the user can retry
    }
  }

  return (
    <ConfirmDialog
      open={open}
      onOpenChange={onOpenChange}
      title={single ? `Deactivate ${single.name}?` : `Deactivate ${customers.length} customers?`}
      description="Deactivated customers keep their history but can't receive new quotations. VENTRA has no way to reactivate a customer yet."
      confirmLabel="Deactivate"
      destructive
      onConfirm={handleConfirm}
    />
  );
}
