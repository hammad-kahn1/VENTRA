"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { addDays } from "date-fns";
import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { useForm } from "react-hook-form";

import { DatePicker, FormActions } from "@/components/forms";
import { Alert } from "@/components/ui/alert";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { toast } from "@/components/ui/sonner";
import { errorMessage } from "@/lib/api";

import { useCreateInvoice } from "../../api";
import { invoiceSchema, toIsoDate, today, type InvoiceFormValues } from "../../schemas";

interface CreateInvoiceDialogProps {
  orderId: string;
  orderNumber: string;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

const defaults = (): InvoiceFormValues => ({ invoice_date: today(), due_date: addDays(today(), 30) });

/** Creates a draft invoice from a fulfilled order, then opens it. */
export function CreateInvoiceDialog({ orderId, orderNumber, open, onOpenChange }: CreateInvoiceDialogProps) {
  const router = useRouter();
  const create = useCreateInvoice(orderId);
  const { control, handleSubmit, reset, formState } = useForm<InvoiceFormValues>({
    resolver: zodResolver(invoiceSchema),
    defaultValues: defaults(),
  });

  useEffect(() => {
    if (open) {
      reset(defaults());
      create.reset();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, reset]);

  async function onSubmit(values: InvoiceFormValues) {
    try {
      const invoice = await create.mutateAsync({
        invoice_date: toIsoDate(values.invoice_date),
        due_date: toIsoDate(values.due_date),
      });
      toast.success("Invoice created", { description: `${invoice.invoice_number}: issue it to send it to the customer.` });
      onOpenChange(false);
      router.push(`/sales/invoices/${invoice.id}`);
    } catch {
      // Shown in the alert below; the dialog stays open.
    }
  }

  return (
    <Dialog open={open} onOpenChange={(next) => (formState.isSubmitting ? undefined : onOpenChange(next))}>
      <DialogContent className="max-w-md">
        <DialogHeader>
          <DialogTitle>Create invoice</DialogTitle>
          <DialogDescription>
            Invoices every line of order {orderNumber}. It starts as a draft until you issue it.
          </DialogDescription>
        </DialogHeader>
        <form onSubmit={handleSubmit(onSubmit)} noValidate className="grid gap-4">
          {create.isError ? (
            <Alert tone="danger" title="The invoice wasn't created">
              {errorMessage(create.error)}
            </Alert>
          ) : null}
          <DatePicker control={control} name="invoice_date" label="Invoice date" required />
          <DatePicker control={control} name="due_date" label="Due date" required hint="Defaults to 30 days after today." />
          <FormActions
            submitLabel="Create invoice"
            isSubmitting={formState.isSubmitting}
            onCancel={() => onOpenChange(false)}
            className="pt-2"
          />
        </form>
      </DialogContent>
    </Dialog>
  );
}
