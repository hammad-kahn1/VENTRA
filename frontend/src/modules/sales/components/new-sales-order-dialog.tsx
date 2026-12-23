"use client";

import Link from "next/link";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";

interface NewSalesOrderDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

/** Sales orders are created by converting accepted quotations in the backend. */
export function NewSalesOrderDialog({ open, onOpenChange }: NewSalesOrderDialogProps) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-lg">
        <DialogHeader>
          <DialogTitle>Create a sales order</DialogTitle>
          <DialogDescription>
            VENTRA creates sales orders from accepted quotations so the customer, products, quantities, and prices stay aligned.
          </DialogDescription>
        </DialogHeader>
        <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
          <Button variant="outline" onClick={() => onOpenChange(false)}>Close</Button>
          <Button asChild>
            <Link href="/sales" onClick={() => onOpenChange(false)}>Open Sales</Link>
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}
