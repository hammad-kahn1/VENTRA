"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { Controller, useForm } from "react-hook-form";

import { DatePicker, FormActions, FormField, TextInput } from "@/components/forms";
import { Alert } from "@/components/ui/alert";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { toast } from "@/components/ui/sonner";
import { errorMessage, newIdempotencyKey, toMoneyString } from "@/lib/api";
import { formatCurrency } from "@/lib/utils";

import { useRecordPayment } from "../../api";
import {
  nullIfBlank,
  paymentSchema,
  toIsoDate,
  today,
  type PaymentFormInput,
  type PaymentFormValues,
} from "../../schemas";

interface PaymentFormProps {
  invoiceId: string;
  invoiceNumber: string;
  outstanding: number;
  onBusyChange: (busy: boolean) => void;
  onDone: () => void;
}

/**
 * Mounted fresh each time the dialog opens, so it starts with clean values and a new
 * idempotency key. The key is kept across retries, so a retry can't pay twice.
 */
function PaymentForm({ invoiceId, invoiceNumber, outstanding, onBusyChange, onDone }: PaymentFormProps) {
  const record = useRecordPayment(invoiceId);
  const [idempotencyKey] = useState(newIdempotencyKey);
  const [schema] = useState(() => paymentSchema(outstanding));
  const { control, handleSubmit, formState } = useForm<PaymentFormInput, unknown, PaymentFormValues>({
    resolver: zodResolver(schema),
    defaultValues: { amount: outstanding, payment_date: today(), reference: "" },
  });

  async function onSubmit(values: PaymentFormValues) {
    onBusyChange(true);
    try {
      await record.mutateAsync({
        idempotencyKey,
        values: {
          amount: toMoneyString(values.amount),
          payment_date: toIsoDate(values.payment_date),
          reference: nullIfBlank(values.reference),
        },
      });
      const fully = Math.abs(values.amount - outstanding) < 0.005;
      toast.success(fully ? "Invoice paid in full" : "Partial payment recorded", {
        description: `${formatCurrency(values.amount)} against ${invoiceNumber}`,
      });
      onDone();
    } catch {
      // Shown in the alert below; the form stays open with the same key for a retry.
    } finally {
      onBusyChange(false);
    }
  }

  return (
    <form onSubmit={handleSubmit(onSubmit)} noValidate className="grid gap-4">
      {record.isError ? (
        <Alert tone="danger" title="The payment wasn't recorded">
          {errorMessage(record.error)}
        </Alert>
      ) : null}
      <Controller
        control={control}
        name="amount"
        render={({ field, fieldState }) => (
          <FormField label="Amount" required error={fieldState.error?.message}>
            {(controlProps) => (
              <Input
                {...controlProps}
                type="number"
                inputMode="decimal"
                min={0}
                step="0.01"
                name={field.name}
                ref={field.ref}
                value={field.value as number | string}
                onChange={field.onChange}
                onBlur={field.onBlur}
                className="tabular-nums"
              />
            )}
          </FormField>
        )}
      />
      <DatePicker control={control} name="payment_date" label="Payment date" required />
      <TextInput control={control} name="reference" label="Reference" hint="e.g. bank transfer ID or cheque number." />
      <FormActions submitLabel="Record payment" isSubmitting={formState.isSubmitting} onCancel={onDone} className="pt-2" />
    </form>
  );
}

interface RecordPaymentDialogProps {
  invoiceId: string;
  invoiceNumber: string;
  outstanding: number;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

/** Records a full or partial payment. Defaults to the full amount still owed. */
export function RecordPaymentDialog({ invoiceId, invoiceNumber, outstanding, open, onOpenChange }: RecordPaymentDialogProps) {
  const [busy, setBusy] = useState(false);
  return (
    <Dialog open={open} onOpenChange={(next) => (busy ? undefined : onOpenChange(next))}>
      <DialogContent className="max-w-md">
        <DialogHeader>
          <DialogTitle>Record payment</DialogTitle>
          <DialogDescription>
            {formatCurrency(outstanding)} is still owed on {invoiceNumber}. Enter less to record a partial payment.
          </DialogDescription>
        </DialogHeader>
        {open ? (
          <PaymentForm
            invoiceId={invoiceId}
            invoiceNumber={invoiceNumber}
            outstanding={outstanding}
            onBusyChange={setBusy}
            onDone={() => onOpenChange(false)}
          />
        ) : null}
      </DialogContent>
    </Dialog>
  );
}
