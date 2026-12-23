"use client";

import { Plus, Trash2 } from "lucide-react";
import { useState } from "react";

import { RecordSelect } from "@/components/forms/record-select";
import { Field } from "@/components/shared/field";
import { FormDialog } from "@/components/shared/form-dialog";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { errorMessage } from "@/hooks/use-action";
import { apiFetch } from "@/lib/api/client";
import type { Product, PurchaseOrder, Supplier } from "@/lib/api/types";
import { formatCurrency, todayIso } from "@/lib/utils";

interface Line {
  product_id: string;
  quantity_ordered: string;
  unit_cost: string;
}

const QTY = /^\d+(\.\d{1,3})?$/;
const MONEY = /^\d+(\.\d{1,2})?$/;

export function PurchaseOrderFormDialog({
  open,
  order,
  suppliers,
  products,
  onOpenChange,
  onSaved,
}: {
  open: boolean;
  order: PurchaseOrder | null;
  suppliers: Supplier[];
  products: Product[];
  onOpenChange: (open: boolean) => void;
  onSaved: (order: PurchaseOrder) => void;
}) {
  const [supplierId, setSupplierId] = useState(order?.supplier_id ?? "");
  const [orderDate, setOrderDate] = useState(order?.order_date ?? todayIso());
  const [expectedDate, setExpectedDate] = useState(order?.expected_date ?? "");
  const [notes, setNotes] = useState(order?.notes ?? "");
  const [lines, setLines] = useState<Line[]>(
    order?.lines.map((line) => ({
      product_id: line.product_id,
      quantity_ordered: String(Number(line.quantity_ordered)),
      unit_cost: line.unit_cost,
    })) ?? [{ product_id: "", quantity_ordered: "1", unit_cost: "0.00" }],
  );
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  const activeSuppliers = suppliers.filter((row) => row.is_active || row.id === order?.supplier_id);
  // Only products that can be stocked can be received into inventory.
  const purchasable = products.filter((row) => row.is_active);
  const total = lines.reduce((sum, line) => {
    const value = Number(line.quantity_ordered) * Number(line.unit_cost);
    return sum + (Number.isFinite(value) ? Math.round(value * 100) : 0);
  }, 0) / 100;

  function updateLine(index: number, patch: Partial<Line>) {
    setLines((current) => current.map((line, i) => (i === index ? { ...line, ...patch } : line)));
  }

  async function submit() {
    setError("");
    if (!supplierId) return setError("Choose a supplier.");
    if (expectedDate && expectedDate < orderDate) return setError("The expected date cannot be before the order date.");
    for (const [index, line] of lines.entries()) {
      if (!line.product_id) return setError(`Choose a product on line ${index + 1}.`);
      if (!QTY.test(line.quantity_ordered.trim()) || Number(line.quantity_ordered) <= 0) {
        return setError(`Enter a quantity above zero with up to 3 decimals on line ${index + 1}.`);
      }
      if (!MONEY.test(line.unit_cost.trim())) return setError(`Enter a unit cost with up to 2 decimals on line ${index + 1}.`);
    }
    setSaving(true);
    try {
      const saved = await apiFetch<PurchaseOrder>(order ? `purchase-orders/${order.id}` : "purchase-orders", {
        method: order ? "PUT" : "POST",
        body: {
          supplier_id: supplierId,
          order_date: orderDate,
          expected_date: expectedDate || null,
          notes: notes.trim() || null,
          lines: lines.map((line) => ({
            product_id: line.product_id,
            quantity_ordered: line.quantity_ordered.trim(),
            unit_cost: line.unit_cost.trim(),
          })),
        },
      });
      onSaved(saved);
    } catch (cause) {
      setError(errorMessage(cause, "The purchase order could not be saved."));
    } finally {
      setSaving(false);
    }
  }

  return (
    <FormDialog
      open={open}
      onOpenChange={onOpenChange}
      title={order ? `Edit ${order.order_number}` : "New purchase order"}
      description="Draft purchase orders can be edited until they are submitted for approval."
      submitLabel={order ? "Save draft" : "Create draft"}
      submitting={saving}
      error={error}
      onSubmit={submit}
      submitDisabled={activeSuppliers.length === 0 || purchasable.length === 0}
      size="xl"
    >
      {activeSuppliers.length === 0 || purchasable.length === 0 ? (
        <Alert tone="warning" title="Records needed first">
          {activeSuppliers.length === 0 ? "Add an active supplier. " : ""}
          {purchasable.length === 0 ? "Add an active product in Inventory." : ""}
        </Alert>
      ) : null}
      <div className="grid gap-4 sm:grid-cols-3">
        <Field label="Supplier" required>
          <RecordSelect value={supplierId} onChange={setSupplierId} placeholder="Choose a supplier" options={activeSuppliers.map((row) => ({ value: row.id, label: row.name }))} />
        </Field>
        <Field label="Order date" required>
          <Input type="date" value={orderDate} onChange={(event) => setOrderDate(event.target.value)} />
        </Field>
        <Field label="Expected delivery">
          <Input type="date" min={orderDate} value={expectedDate} onChange={(event) => setExpectedDate(event.target.value)} />
        </Field>
      </div>
      <section aria-labelledby="po-lines" className="grid gap-3">
        <div className="flex items-center justify-between">
          <h3 id="po-lines" className="text-sm font-semibold">Lines</h3>
          <Button type="button" size="sm" variant="outline" disabled={lines.length >= 100} onClick={() => setLines((current) => [...current, { product_id: "", quantity_ordered: "1", unit_cost: "0.00" }])}>
            <Plus aria-hidden /> Add line
          </Button>
        </div>
        {lines.map((line, index) => (
          <div key={index} className="grid gap-3 rounded-lg border border-border p-3 sm:grid-cols-[minmax(0,1fr)_7rem_8rem_auto] sm:items-end">
            <Field label="Product" required>
              <RecordSelect value={line.product_id} onChange={(value) => updateLine(index, { product_id: value })} placeholder="Choose product" options={purchasable.map((row) => ({ value: row.id, label: `${row.sku} · ${row.name}` }))} />
            </Field>
            <Field label="Quantity" required>
              <Input inputMode="decimal" value={line.quantity_ordered} onChange={(event) => updateLine(index, { quantity_ordered: event.target.value })} />
            </Field>
            <Field label="Unit cost" required>
              <Input inputMode="decimal" value={line.unit_cost} onChange={(event) => updateLine(index, { unit_cost: event.target.value })} />
            </Field>
            <Button type="button" variant="ghost" size="icon" className="text-danger hover:bg-danger-soft" aria-label={`Remove line ${index + 1}`} disabled={lines.length <= 1} onClick={() => setLines((current) => current.filter((_, i) => i !== index))}>
              <Trash2 aria-hidden />
            </Button>
          </div>
        ))}
        <p className="flex justify-end gap-3 border-t border-border pt-3 text-sm">
          <span className="text-muted-foreground">Estimated total</span>
          <strong className="tabular-nums">{formatCurrency(total)}</strong>
        </p>
      </section>
      <Field label="Notes">
        <Textarea rows={2} maxLength={4000} value={notes} onChange={(event) => setNotes(event.target.value)} />
      </Field>
    </FormDialog>
  );
}
