"use client";

import { useState } from "react";

import { RecordSelect } from "@/components/forms/record-select";
import { Field } from "@/components/shared/field";
import { FormDialog } from "@/components/shared/form-dialog";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { errorMessage } from "@/hooks/use-action";
import { apiFetch } from "@/lib/api/client";
import type { InventoryTransaction, Product } from "@/lib/api/types";
import { formatQuantity } from "@/lib/utils";

const QUANTITY_PATTERN = /^\d{1,15}(\.\d{1,3})?$/;

export type MovementType = "stock_in" | "stock_out";

/** A manual stock adjustment: a receipt outside purchasing, a write-off, a count correction. */
export function StockMovementDialog({
  open,
  type,
  products,
  onHand,
  initialProductId,
  onOpenChange,
  onSaved,
}: {
  open: boolean;
  type: MovementType;
  products: Product[];
  onHand: (productId: string) => number;
  initialProductId?: string;
  onOpenChange: (open: boolean) => void;
  onSaved: (transaction: InventoryTransaction) => void;
}) {
  const [productId, setProductId] = useState(initialProductId ?? "");
  const [quantity, setQuantity] = useState("");
  const [reference, setReference] = useState("");
  const [notes, setNotes] = useState("");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const options = products
    .filter((row) => row.tracks_inventory && (row.is_active || row.id === initialProductId))
    .map((row) => ({ value: row.id, label: `${row.sku} · ${row.name}` }));
  const available = productId ? onHand(productId) : null;
  const isOut = type === "stock_out";

  async function submit() {
    setError("");
    if (!productId) return setError("Choose a product.");
    const value = quantity.trim();
    if (!QUANTITY_PATTERN.test(value) || Number(value) <= 0) {
      return setError("Enter a quantity greater than zero with at most three decimal places.");
    }
    if (isOut && available !== null && Number(value) > available) {
      return setError(`Only ${formatQuantity(available)} on hand.`);
    }
    setSaving(true);
    try {
      const saved = await apiFetch<InventoryTransaction>(`inventory/${isOut ? "stock-out" : "stock-in"}`, {
        method: "POST",
        body: { product_id: productId, quantity: value, reference: reference.trim() || null, notes: notes.trim() || null },
      });
      onSaved(saved);
    } catch (cause) {
      setError(errorMessage(cause, "The stock movement could not be recorded."));
    } finally {
      setSaving(false);
    }
  }

  return (
    <FormDialog
      open={open}
      onOpenChange={onOpenChange}
      title={isOut ? "Record stock out" : "Record stock in"}
      description={
        isOut
          ? "Remove stock for write-offs, damage or internal use. Sales fulfilment removes stock automatically."
          : "Add stock received outside a purchase order, or correct a count. Goods receipts add stock automatically."
      }
      submitLabel={isOut ? "Remove stock" : "Add stock"}
      submitting={saving}
      error={error}
      onSubmit={submit}
    >
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Product" required className="sm:col-span-2" hint={available !== null ? `${formatQuantity(available)} on hand` : undefined}>
          <RecordSelect value={productId} onChange={setProductId} options={options} placeholder={options.length ? "Choose a product…" : "No stock-tracked products"} />
        </Field>
        <Field label="Quantity" required>
          <Input inputMode="decimal" value={quantity} onChange={(event) => setQuantity(event.target.value)} />
        </Field>
        <Field label="Reference">
          <Input value={reference} maxLength={120} onChange={(event) => setReference(event.target.value)} />
        </Field>
        <Field label="Notes" className="sm:col-span-2">
          <Textarea rows={2} value={notes} maxLength={2000} onChange={(event) => setNotes(event.target.value)} />
        </Field>
      </div>
    </FormDialog>
  );
}
