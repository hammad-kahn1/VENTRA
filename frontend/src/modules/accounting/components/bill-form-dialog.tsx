"use client";

import { Copy, Plus, Trash2 } from "lucide-react";
import { useMemo, useState } from "react";

import { RecordSelect } from "@/components/forms/record-select";
import { Field } from "@/components/shared/field";
import { FormDialog } from "@/components/shared/form-dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { errorMessage } from "@/hooks/use-action";
import { apiFetch } from "@/lib/api/client";
import type { GoodsReceipt, Product, PurchaseOrder, Supplier, SupplierBill } from "@/lib/api/types";
import { addDaysIso, formatCurrency, formatDate, todayIso } from "@/lib/utils";

interface Line {
  description: string;
  quantity: string;
  unit_price: string;
}

const QTY = /^\d+(\.\d{1,3})?$/;
const MONEY = /^\d+(\.\d{1,2})?$/;
const blankLine: Line = { description: "", quantity: "1", unit_price: "0.00" };

/** Records a supplier's invoice as a draft bill, optionally linked to a purchase order and receipt. */
export function BillFormDialog({
  open,
  suppliers,
  purchaseOrders,
  receipts,
  products,
  initialPurchaseOrderId,
  onOpenChange,
  onSaved,
}: {
  open: boolean;
  suppliers: Supplier[];
  purchaseOrders: PurchaseOrder[];
  receipts: GoodsReceipt[];
  products: Product[];
  initialPurchaseOrderId?: string;
  onOpenChange: (open: boolean) => void;
  onSaved: (bill: SupplierBill) => void;
}) {
  const initialOrder = purchaseOrders.find((row) => row.id === initialPurchaseOrderId);
  const names = useMemo(() => new Map(products.map((row) => [row.id, `${row.sku} · ${row.name}`])), [products]);
  const [supplierId, setSupplierId] = useState(initialOrder?.supplier_id ?? "");
  const [orderId, setOrderId] = useState(initialOrder?.id ?? "");
  const [receiptId, setReceiptId] = useState("");
  const [reference, setReference] = useState("");
  const [billDate, setBillDate] = useState(todayIso());
  const [dueDate, setDueDate] = useState(addDaysIso(todayIso(), 30));
  const [lines, setLines] = useState<Line[]>(() => (initialOrder ? linesFromOrder(initialOrder) : [blankLine]));
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  function linesFromOrder(order: PurchaseOrder): Line[] {
    return order.lines.map((line) => ({
      description: `${order.order_number} · ${names.get(line.product_id) ?? "Product"}`,
      quantity: String(Number(line.quantity_ordered)),
      unit_price: line.unit_cost,
    }));
  }

  function linesFromReceipt(receipt: GoodsReceipt, order: PurchaseOrder): Line[] {
    const orderLines = new Map(order.lines.map((line) => [line.id, line]));
    return receipt.lines.map((line) => {
      const source = orderLines.get(line.purchase_order_line_id);
      return {
        description: `${receipt.receipt_number} · ${source ? names.get(source.product_id) ?? "Product" : "Received goods"}`,
        quantity: String(Number(line.quantity)),
        unit_price: source?.unit_cost ?? "0.00",
      };
    });
  }

  const supplierOrders = purchaseOrders.filter(
    (row) => row.supplier_id === supplierId && row.status !== "draft" && row.status !== "cancelled",
  );
  const order = purchaseOrders.find((row) => row.id === orderId);
  const orderReceipts = receipts.filter((row) => row.purchase_order_id === orderId);
  const receipt = receipts.find((row) => row.id === receiptId);
  const total = lines.reduce((sum, line) => {
    const value = Number(line.quantity) * Number(line.unit_price);
    return sum + (Number.isFinite(value) ? Math.round(value * 100) : 0);
  }, 0) / 100;

  function updateLine(index: number, patch: Partial<Line>) {
    setLines((current) => current.map((line, i) => (i === index ? { ...line, ...patch } : line)));
  }

  async function submit() {
    setError("");
    if (!supplierId) return setError("Choose a supplier.");
    if (!billDate || !dueDate) return setError("Enter the bill date and the due date.");
    if (dueDate < billDate) return setError("The due date cannot be before the bill date.");
    for (const [index, line] of lines.entries()) {
      if (!line.description.trim()) return setError(`Describe line ${index + 1}.`);
      if (!QTY.test(line.quantity.trim()) || Number(line.quantity) <= 0) return setError(`Enter a quantity above zero on line ${index + 1}.`);
      if (!MONEY.test(line.unit_price.trim())) return setError(`Enter a price with up to 2 decimals on line ${index + 1}.`);
    }
    setSaving(true);
    try {
      const bill = await apiFetch<SupplierBill>("supplier-bills", {
        method: "POST",
        body: {
          supplier_id: supplierId,
          purchase_order_id: orderId || null,
          goods_receipt_id: receiptId || null,
          supplier_invoice_reference: reference.trim() || null,
          bill_date: billDate,
          due_date: dueDate,
          lines: lines.map((line) => ({
            description: line.description.trim(),
            quantity: line.quantity.trim(),
            unit_price: line.unit_price.trim(),
          })),
        },
      });
      onSaved(bill);
    } catch (cause) {
      setError(errorMessage(cause, "The bill could not be saved."));
    } finally {
      setSaving(false);
    }
  }

  return (
    <FormDialog
      open={open}
      onOpenChange={onOpenChange}
      title="Record supplier bill"
      description="Saved as a draft. Issue it to add it to accounts payable."
      submitLabel="Save draft bill"
      submitting={saving}
      error={error}
      onSubmit={submit}
      size="xl"
    >
      <div className="grid gap-4 sm:grid-cols-3">
        <Field label="Supplier" required>
          <RecordSelect
            value={supplierId}
            onChange={(value) => {
              setSupplierId(value);
              setOrderId("");
              setReceiptId("");
            }}
            placeholder="Choose a supplier"
            options={suppliers.filter((row) => row.is_active || row.id === supplierId).map((row) => ({ value: row.id, label: row.name }))}
          />
        </Field>
        <Field label="Purchase order">
          <RecordSelect
            value={orderId}
            onChange={(value) => {
              setOrderId(value);
              setReceiptId("");
            }}
            noneLabel="Not linked"
            disabled={!supplierId}
            options={supplierOrders.map((row) => ({ value: row.id, label: `${row.order_number} · ${formatDate(row.order_date, "short")}` }))}
          />
        </Field>
        <Field label="Goods receipt">
          <RecordSelect
            value={receiptId}
            onChange={setReceiptId}
            noneLabel="Not linked"
            disabled={!orderId}
            options={orderReceipts.map((row) => ({ value: row.id, label: `${row.receipt_number} · ${formatDate(row.received_at, "short")}` }))}
          />
        </Field>
        <Field label="Supplier invoice no.">
          <Input value={reference} maxLength={120} onChange={(event) => setReference(event.target.value)} />
        </Field>
        <Field label="Bill date" required>
          <Input type="date" value={billDate} onChange={(event) => setBillDate(event.target.value)} />
        </Field>
        <Field label="Due date" required>
          <Input type="date" min={billDate} value={dueDate} onChange={(event) => setDueDate(event.target.value)} />
        </Field>
      </div>
      <section aria-labelledby="bill-lines" className="grid gap-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 id="bill-lines" className="text-sm font-semibold">Lines</h3>
          <div className="flex flex-wrap gap-2">
            {order ? (
              <Button type="button" size="sm" variant="outline" onClick={() => setLines(receipt ? linesFromReceipt(receipt, order) : linesFromOrder(order))}>
                <Copy aria-hidden /> Copy from {receipt ? receipt.receipt_number : order.order_number}
              </Button>
            ) : null}
            <Button type="button" size="sm" variant="outline" disabled={lines.length >= 100} onClick={() => setLines((current) => [...current, blankLine])}>
              <Plus aria-hidden /> Add line
            </Button>
          </div>
        </div>
        {lines.map((line, index) => (
          <div key={index} className="grid gap-3 rounded-lg border border-border p-3 sm:grid-cols-[minmax(0,1fr)_7rem_8rem_auto] sm:items-end">
            <Field label="Description" required>
              <Input value={line.description} maxLength={2000} onChange={(event) => updateLine(index, { description: event.target.value })} />
            </Field>
            <Field label="Quantity" required>
              <Input inputMode="decimal" value={line.quantity} onChange={(event) => updateLine(index, { quantity: event.target.value })} />
            </Field>
            <Field label="Unit price" required>
              <Input inputMode="decimal" value={line.unit_price} onChange={(event) => updateLine(index, { unit_price: event.target.value })} />
            </Field>
            <Button type="button" variant="ghost" size="icon" className="text-danger hover:bg-danger-soft" aria-label={`Remove line ${index + 1}`} disabled={lines.length <= 1} onClick={() => setLines((current) => current.filter((_, i) => i !== index))}>
              <Trash2 aria-hidden />
            </Button>
          </div>
        ))}
        <p className="flex justify-end gap-3 border-t border-border pt-3 text-sm">
          <span className="text-muted-foreground">Bill total</span>
          <strong className="tabular-nums">{formatCurrency(total)}</strong>
        </p>
      </section>
    </FormDialog>
  );
}
