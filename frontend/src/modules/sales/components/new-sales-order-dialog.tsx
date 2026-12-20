"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";

import { DatePicker, FormActions, SelectField, TextareaField, TextInput } from "@/components/forms";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { toast } from "@/components/ui/sonner";
import { delay } from "@/lib/api";

import {
  demoCustomers,
  priorityOptions,
  salesOrderSchema,
  type SalesOrderFormInput,
  type SalesOrderFormValues,
} from "../schema";

const defaults: SalesOrderFormInput = {
  customerId: "",
  reference: "",
  orderDate: undefined as unknown as Date,
  deliveryDate: undefined,
  priority: "normal",
  notes: "",
};

interface NewSalesOrderDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

export function NewSalesOrderDialog({ open, onOpenChange }: NewSalesOrderDialogProps) {
  const form = useForm<SalesOrderFormInput, unknown, SalesOrderFormValues>({
    resolver: zodResolver(salesOrderSchema),
    defaultValues: defaults,
  });
  const { control, handleSubmit, reset, formState } = form;

  function close() {
    onOpenChange(false);
    reset(defaults);
  }

  async function onSubmit(values: SalesOrderFormValues) {
    // Replaced by a POST to /sales/orders when the Sales module is connected.
    await delay(900);
    const customer = demoCustomers.find((c) => c.value === values.customerId)?.label;
    toast.success("Draft sales order created", {
      description: `${customer ?? "Customer"} · ${values.priority} priority`,
    });
    close();
  }

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        if (formState.isSubmitting) return;
        if (next) onOpenChange(true);
        else close();
      }}
    >
      <DialogContent className="max-w-xl">
        <DialogHeader>
          <DialogTitle>New sales order</DialogTitle>
          <DialogDescription>
            Create a draft order. You can add line items and confirm it from Sales.
          </DialogDescription>
        </DialogHeader>
        <form onSubmit={handleSubmit(onSubmit)} noValidate className="grid gap-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <SelectField
              control={control}
              name="customerId"
              label="Customer"
              placeholder="Choose a customer"
              options={demoCustomers}
              required
            />
            <TextInput
              control={control}
              name="reference"
              label="Customer reference"
              placeholder="e.g. PO-88412"
              hint="Optional. Their purchase order number."
            />
            <DatePicker control={control} name="orderDate" label="Order date" required />
            <DatePicker control={control} name="deliveryDate" label="Requested delivery" />
            <SelectField
              control={control}
              name="priority"
              label="Priority"
              options={priorityOptions}
              required
            />
          </div>
          <TextareaField
            control={control}
            name="notes"
            label="Notes"
            placeholder="Delivery instructions or internal notes"
            rows={3}
          />
          <FormActions
            submitLabel="Create draft"
            isSubmitting={formState.isSubmitting}
            onCancel={close}
            className="pt-2"
          />
        </form>
      </DialogContent>
    </Dialog>
  );
}
