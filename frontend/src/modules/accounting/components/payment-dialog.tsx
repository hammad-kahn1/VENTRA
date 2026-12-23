"use client";

import { useState } from "react";

import { Field } from "@/components/shared/field";
import { FormDialog } from "@/components/shared/form-dialog";
import { Input } from "@/components/ui/input";
import { errorMessage } from "@/hooks/use-action";
import { apiFetch, newIdempotencyKey } from "@/lib/api/client";
import { formatMoney, todayIso } from "@/lib/utils";

const MONEY_PATTERN = /^\d{1,12}(\.\d{1,2})?$/;

/**
 * Records a payment against an invoice or supplier bill. One idempotency key is created
 * per dialog open, so a retried or double-clicked submit is applied exactly once.
 */
export function PaymentDialog<T>({
  open,
  title,
  documentNumber,
  outstanding,
  path,
  onOpenChange,
  onSaved,
}: {
  open: boolean;
  title: string;
  documentNumber: string;
  outstanding: string;
  path: string;
  onOpenChange: (open: boolean) => void;
  onSaved: (payment: T) => void;
}) {
  const [idempotencyKey] = useState(newIdempotencyKey);
  const [amount, setAmount] = useState(outstanding);
  const [paymentDate, setPaymentDate] = useState(todayIso);
  const [reference, setReference] = useState("");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  async function submit() {
    setError("");
    const trimmed = amount.trim();
    if (!MONEY_PATTERN.test(trimmed) || Number(trimmed) <= 0) {
      return setError("Enter an amount greater than zero with at most two decimal places.");
    }
    if (Math.round(Number(trimmed) * 100) > Math.round(Number(outstanding) * 100)) {
      return setError(`The amount cannot exceed the outstanding balance of ${formatMoney(outstanding)}.`);
    }
    if (!paymentDate) return setError("Choose the payment date.");
    if (paymentDate > todayIso()) return setError("The payment date cannot be in the future.");
    setSaving(true);
    try {
      const saved = await apiFetch<T>(path, {
        method: "POST",
        headers: { "Idempotency-Key": idempotencyKey },
        body: { amount: trimmed, payment_date: paymentDate, reference: reference.trim() || null },
      });
      onSaved(saved);
    } catch (cause) {
      setError(errorMessage(cause, "The payment could not be recorded."));
    } finally {
      setSaving(false);
    }
  }

  return (
    <FormDialog
      open={open}
      onOpenChange={onOpenChange}
      title={title}
      description={`${documentNumber} · outstanding ${formatMoney(outstanding)}`}
      submitLabel="Record payment"
      submitting={saving}
      error={error}
      onSubmit={submit}
    >
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Amount" required>
          <Input inputMode="decimal" value={amount} onChange={(event) => setAmount(event.target.value)} autoFocus />
        </Field>
        <Field label="Payment date" required>
          <Input type="date" value={paymentDate} max={todayIso()} onChange={(event) => setPaymentDate(event.target.value)} />
        </Field>
        <Field label="Reference" hint="Bank transfer ID, cheque number or receipt." className="sm:col-span-2">
          <Input value={reference} maxLength={120} onChange={(event) => setReference(event.target.value)} />
        </Field>
      </div>
    </FormDialog>
  );
}
