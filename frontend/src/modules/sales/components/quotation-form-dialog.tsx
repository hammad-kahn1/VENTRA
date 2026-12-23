"use client";

import { Plus, Trash2 } from "lucide-react";
import { useState } from "react";

import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { ApiError, apiFetch } from "@/lib/api/client";
import { formatCurrency } from "@/lib/utils";

import { emptyQuotationForm, quotationSchema, type QuotationFormValues } from "../schema";
import type { Customer, Product, Quotation } from "@/lib/api/types";

interface QuotationInput {
  customer_id: string;
  valid_until: string | null;
  notes: string | null;
  lines: { product_id: string; quantity: number; unit_price: number }[];
}

interface QuotationFormDialogProps {
  open: boolean;
  quotation: Quotation | null;
  customers: Customer[];
  products: Product[];
  onOpenChange: (open: boolean) => void;
  onSaved: (quotation: Quotation) => void;
}

export function QuotationFormDialog({
  open,
  quotation,
  customers,
  products,
  onOpenChange,
  onSaved,
}: QuotationFormDialogProps) {
  const [values, setValues] = useState<QuotationFormValues>(() => quotation ? {
    customer_id: quotation.customer_id,
    valid_until: quotation.valid_until ?? "",
    notes: quotation.notes ?? "",
    lines: quotation.lines.map((line) => ({
      product_id: line.product_id,
      quantity: String(line.quantity),
      unit_price: String(line.unit_price),
    })),
  } : emptyQuotationForm);
  const [error, setError] = useState("");
  const [fieldError, setFieldError] = useState("");
  const [saving, setSaving] = useState(false);

  function update<K extends keyof QuotationFormValues>(key: K, value: QuotationFormValues[K]) {
    setValues((current) => ({ ...current, [key]: value }));
  }

  function updateLine(index: number, key: "product_id" | "quantity" | "unit_price", value: string) {
    setValues((current) => ({
      ...current,
      lines: current.lines.map((line, lineIndex) => lineIndex === index ? { ...line, [key]: value } : line),
    }));
  }

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    const parsed = quotationSchema.safeParse(values);
    if (!parsed.success) {
      setFieldError(parsed.error.issues[0]?.message ?? "Check the quotation details.");
      return;
    }
    setFieldError("");
    const clean = parsed.data;
    const body: QuotationInput = {
      customer_id: clean.customer_id,
      valid_until: clean.valid_until || null,
      notes: clean.notes || null,
      lines: clean.lines.map((line) => ({
        product_id: line.product_id,
        quantity: line.quantity,
        unit_price: line.unit_price,
      })),
    };
    setSaving(true);
    try {
      const saved = await apiFetch<Quotation>(quotation ? `quotations/${quotation.id}` : "quotations", {
        method: quotation ? "PUT" : "POST",
        body,
      });
      onSaved(saved);
      onOpenChange(false);
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : "Quotation could not be saved.");
    } finally {
      setSaving(false);
    }
  }

  const activeCustomers = customers.filter((customer) => customer.is_active);
  const activeProducts = products.filter((product) => product.is_active);
  const total = values.lines.reduce((sum, line) => {
    const quantity = Number(line.quantity);
    const price = Number(line.unit_price);
    return sum + (Number.isFinite(quantity) && Number.isFinite(price) ? quantity * price : 0);
  }, 0);

  return (
    <Dialog open={open} onOpenChange={(next) => (saving ? undefined : onOpenChange(next))}>
      <DialogContent className="max-h-[90vh] max-w-3xl overflow-y-auto">
        <DialogHeader>
          <DialogTitle>{quotation ? `Edit ${quotation.quote_number}` : "New quotation"}</DialogTitle>
          <DialogDescription>Choose an active customer and add products from the catalog.</DialogDescription>
        </DialogHeader>
        <form className="grid gap-5" onSubmit={submit} noValidate>
          {error ? <Alert tone="danger" title="Quotation could not be saved">{error}</Alert> : null}
          {fieldError ? <p className="text-sm text-danger" role="alert">{fieldError}</p> : null}
          {(activeCustomers.length === 0 || activeProducts.length === 0) ? (
            <Alert tone="warning" title="Required records are missing">
              {activeCustomers.length === 0 ? "Add an active customer. " : ""}
              {activeProducts.length === 0 ? "Add an active product in the catalog." : ""}
            </Alert>
          ) : null}
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Customer" required>
              <Select value={values.customer_id} onValueChange={(value) => update("customer_id", value)}>
                <SelectTrigger><SelectValue placeholder="Choose a customer" /></SelectTrigger>
                <SelectContent>
                  {activeCustomers.map((customer) => <SelectItem key={customer.id} value={customer.id}>{customer.name}</SelectItem>)}
                </SelectContent>
              </Select>
            </Field>
            <Field label="Valid until">
              <Input type="date" value={values.valid_until} onChange={(event) => update("valid_until", event.target.value)} />
            </Field>
          </div>

          <section aria-labelledby="quotation-lines-title" className="grid gap-3">
            <div className="flex items-center justify-between gap-3">
              <h3 id="quotation-lines-title" className="text-sm font-semibold">Line items</h3>
              <Button
                type="button"
                size="sm"
                variant="outline"
                disabled={values.lines.length >= 100}
                onClick={() => update("lines", [...values.lines, { product_id: "", quantity: "1", unit_price: "0" }])}
              >
                <Plus aria-hidden /> Add line
              </Button>
            </div>
            {values.lines.map((line, index) => (
              <div key={index} className="grid gap-3 rounded-lg border border-border p-3 sm:grid-cols-[minmax(0,1fr)_6.5rem_8rem_auto] sm:items-end">
                <Field label="Product" required>
                  <Select value={line.product_id} onValueChange={(value) => updateLine(index, "product_id", value)}>
                    <SelectTrigger><SelectValue placeholder="Choose product" /></SelectTrigger>
                    <SelectContent>
                      {activeProducts.map((product) => (
                        <SelectItem key={product.id} value={product.id}>{product.sku} · {product.name}</SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </Field>
                <Field label="Quantity" required>
                  <Input type="number" min="0.001" step="0.001" value={String(line.quantity)} onChange={(event) => updateLine(index, "quantity", event.target.value)} />
                </Field>
                <Field label="Unit price" required>
                  <Input type="number" min="0" step="0.01" value={String(line.unit_price)} onChange={(event) => updateLine(index, "unit_price", event.target.value)} />
                </Field>
                <Button
                  type="button"
                  variant="ghost"
                  size="icon"
                  aria-label={`Remove line ${index + 1}`}
                  disabled={values.lines.length <= 1}
                  onClick={() => update("lines", values.lines.filter((_, lineIndex) => lineIndex !== index))}
                  className="text-danger hover:bg-danger-soft"
                >
                  <Trash2 aria-hidden />
                </Button>
              </div>
            ))}
            <div className="flex justify-end border-t border-border pt-3 text-sm">
              <span className="mr-3 text-muted-foreground">Subtotal</span>
              <strong className="tabular-nums">{formatCurrency(total)}</strong>
            </div>
          </section>

          <Field label="Notes">
            <Textarea rows={3} maxLength={4000} value={values.notes} onChange={(event) => update("notes", event.target.value)} />
          </Field>
          <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
            <Button type="button" variant="outline" disabled={saving} onClick={() => onOpenChange(false)}>Cancel</Button>
            <Button type="submit" loading={saving} disabled={activeCustomers.length === 0 || activeProducts.length === 0}>
              {quotation ? "Save quotation" : "Create draft quotation"}
            </Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function Field({
  label,
  required = false,
  children,
}: {
  label: string;
  required?: boolean;
  children: React.ReactNode;
}) {
  return <label className="min-w-0"><span className="mb-1.5 block text-sm font-medium">{label}{required ? " *" : ""}</span>{children}</label>;
}
