"use client";

import { useState } from "react";

import { Field } from "@/components/shared/field";
import { FormDialog } from "@/components/shared/form-dialog";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { errorMessage } from "@/hooks/use-action";
import { apiFetch, newIdempotencyKey } from "@/lib/api/client";
import type { GoodsReceipt, Product, PurchaseOrder } from "@/lib/api/types";
import { formatQuantity } from "@/lib/utils";

const QTY = /^\d+(\.\d{1,3})?$/;

/** Receives some or all of an approved order into stock. */
export function ReceiveGoodsDialog({
  open,
  order,
  products,
  onOpenChange,
  onReceived,
}: {
  open: boolean;
  order: PurchaseOrder;
  products: Product[];
  onOpenChange: (open: boolean) => void;
  onReceived: (receipt: GoodsReceipt) => void;
}) {
  const names = new Map(products.map((row) => [row.id, `${row.sku} · ${row.name}`]));
  const outstanding = order.lines
    .map((line) => ({ line, remaining: Number(line.quantity_ordered) - Number(line.quantity_received) }))
    .filter((entry) => entry.remaining > 0);
  const [quantities, setQuantities] = useState<Record<string, string>>(
    () => Object.fromEntries(outstanding.map(({ line, remaining }) => [line.id, String(Number(remaining.toFixed(3)))])),
  );
  const [reference, setReference] = useState("");
  const [notes, setNotes] = useState("");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  // One key per receipt attempt: retrying after a network failure cannot post the goods twice.
  const [idempotencyKey] = useState(newIdempotencyKey);

  async function submit() {
    setError("");
    const lines = [];
    for (const { line, remaining } of outstanding) {
      const value = (quantities[line.id] ?? "").trim();
      if (value === "" || Number(value) === 0) continue;
      if (!QTY.test(value)) return setError(`Use a positive quantity with up to 3 decimals for ${names.get(line.product_id) ?? "a line"}.`);
      if (Number(value) > remaining + 1e-9) {
        return setError(`Only ${formatQuantity(remaining)} remain to receive for ${names.get(line.product_id) ?? "a line"}.`);
      }
      lines.push({ purchase_order_line_id: line.id, quantity: value });
    }
    if (lines.length === 0) return setError("Enter a quantity for at least one line.");
    setSaving(true);
    try {
      const receipt = await apiFetch<GoodsReceipt>(`purchase-orders/${order.id}/receipts`, {
        method: "POST",
        headers: { "Idempotency-Key": idempotencyKey },
        body: { reference: reference.trim() || null, notes: notes.trim() || null, lines },
      });
      onReceived(receipt);
    } catch (cause) {
      setError(errorMessage(cause, "The goods receipt could not be posted."));
    } finally {
      setSaving(false);
    }
  }

  return (
    <FormDialog
      open={open}
      onOpenChange={onOpenChange}
      title={`Receive goods for ${order.order_number}`}
      description="Received quantities are added to inventory immediately. Leave a line at 0 to receive it later."
      submitLabel="Post receipt"
      submitting={saving}
      error={error}
      onSubmit={submit}
      size="lg"
    >
      <div className="overflow-x-auto rounded-lg border border-border">
        <table className="w-full min-w-[32rem] text-sm">
          <thead className="bg-muted text-left text-xs uppercase text-muted-foreground">
            <tr>
              <th scope="col" className="px-3 py-2">Product</th>
              <th scope="col" className="px-3 py-2 text-right">Ordered</th>
              <th scope="col" className="px-3 py-2 text-right">Received</th>
              <th scope="col" className="px-3 py-2 text-right">Receive now</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {outstanding.map(({ line }) => (
              <tr key={line.id}>
                <td className="px-3 py-2">{names.get(line.product_id) ?? "Product"}</td>
                <td className="px-3 py-2 text-right tabular-nums">{formatQuantity(line.quantity_ordered)}</td>
                <td className="px-3 py-2 text-right tabular-nums">{formatQuantity(line.quantity_received)}</td>
                <td className="px-3 py-2 text-right">
                  <Input
                    inputMode="decimal"
                    aria-label={`Quantity to receive for ${names.get(line.product_id) ?? "line"}`}
                    className="ml-auto w-28 text-right"
                    value={quantities[line.id] ?? ""}
                    onChange={(event) => setQuantities((current) => ({ ...current, [line.id]: event.target.value }))}
                  />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Delivery reference" hint="For example the supplier’s delivery note number.">
          <Input value={reference} maxLength={120} onChange={(event) => setReference(event.target.value)} />
        </Field>
        <Field label="Notes">
          <Textarea rows={2} maxLength={2000} value={notes} onChange={(event) => setNotes(event.target.value)} />
        </Field>
      </div>
    </FormDialog>
  );
}
