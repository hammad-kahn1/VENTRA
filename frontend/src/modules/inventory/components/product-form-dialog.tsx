"use client";

import { useState } from "react";

import { RecordSelect } from "@/components/forms/record-select";
import { Field } from "@/components/shared/field";
import { FormDialog } from "@/components/shared/form-dialog";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { errorMessage } from "@/hooks/use-action";
import { apiFetch } from "@/lib/api/client";
import type { Product, ProductCategory, ProductType, Unit } from "@/lib/api/types";

const QUANTITY_PATTERN = /^\d{1,15}(\.\d{1,3})?$/;
const TYPE_OPTIONS: { value: ProductType; label: string }[] = [
  { value: "inventory", label: "Stocked item" },
  { value: "non_inventory", label: "Non-stocked item" },
  { value: "service", label: "Service" },
];

export function CheckboxField({
  label,
  hint,
  checked,
  disabled,
  onChange,
}: {
  label: string;
  hint?: string;
  checked: boolean;
  disabled?: boolean;
  onChange: (checked: boolean) => void;
}) {
  return (
    <label className="flex items-start gap-3 text-sm">
      <input
        type="checkbox"
        className="mt-0.5 size-4 rounded border-border accent-primary"
        checked={checked}
        disabled={disabled}
        onChange={(event) => onChange(event.target.checked)}
      />
      <span>
        <span className="font-medium">{label}</span>
        {hint ? <span className="block text-xs text-muted-foreground">{hint}</span> : null}
      </span>
    </label>
  );
}

export function ProductFormDialog({
  open,
  product,
  categories,
  units,
  onOpenChange,
  onSaved,
}: {
  open: boolean;
  product: Product | null;
  categories: ProductCategory[];
  units: Unit[];
  onOpenChange: (open: boolean) => void;
  onSaved: (product: Product) => void;
}) {
  const [sku, setSku] = useState(product?.sku ?? "");
  const [name, setName] = useState(product?.name ?? "");
  const [description, setDescription] = useState(product?.description ?? "");
  const [categoryId, setCategoryId] = useState(product?.category_id ?? "");
  const [unitId, setUnitId] = useState(product?.unit_id ?? "");
  const [productType, setProductType] = useState<ProductType>(product?.product_type ?? "inventory");
  const [tracksInventory, setTracksInventory] = useState(product?.tracks_inventory ?? true);
  const [reorderLevel, setReorderLevel] = useState(product?.reorder_level ?? "");
  const [isActive, setIsActive] = useState(product?.is_active ?? true);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  const tracks = productType === "inventory" && tracksInventory;
  // Inactive categories and units stay selectable only when the product already uses them.
  const categoryOptions = categories
    .filter((row) => row.is_active || row.id === product?.category_id)
    .map((row) => ({ value: row.id, label: row.name }));
  const unitOptions = units
    .filter((row) => row.is_active || row.id === product?.unit_id)
    .map((row) => ({ value: row.id, label: `${row.name} (${row.code})` }));

  async function submit() {
    setError("");
    if (!sku.trim()) return setError("Enter a SKU.");
    if (!name.trim()) return setError("Enter the product name.");
    if (!unitId) return setError("Choose a unit of measure.");
    const level = reorderLevel.trim();
    if (tracks && level && !QUANTITY_PATTERN.test(level)) {
      return setError("The reorder level must be a positive number with at most three decimal places.");
    }
    setSaving(true);
    try {
      const saved = await apiFetch<Product>(product ? `products/${product.id}` : "products", {
        method: product ? "PUT" : "POST",
        body: {
          sku: sku.trim(),
          name: name.trim(),
          description: description.trim() || null,
          category_id: categoryId || null,
          unit_id: unitId,
          product_type: productType,
          tracks_inventory: tracks,
          reorder_level: tracks && level ? level : null,
          is_active: isActive,
        },
      });
      onSaved(saved);
    } catch (cause) {
      setError(errorMessage(cause, "The product could not be saved."));
    } finally {
      setSaving(false);
    }
  }

  return (
    <FormDialog
      open={open}
      onOpenChange={onOpenChange}
      title={product ? `Edit ${product.name}` : "Add product"}
      description="Products are used on quotations, orders, purchase orders and stock movements."
      submitLabel={product ? "Save product" : "Add product"}
      submitting={saving}
      error={error}
      onSubmit={submit}
      size="lg"
    >
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="SKU" required hint="Stored in upper case; must be unique.">
          <Input value={sku} maxLength={64} onChange={(event) => setSku(event.target.value)} autoFocus />
        </Field>
        <Field label="Name" required>
          <Input value={name} maxLength={200} onChange={(event) => setName(event.target.value)} />
        </Field>
        <Field label="Type" required>
          <RecordSelect value={productType} onChange={(value) => setProductType(value as ProductType)} options={TYPE_OPTIONS} />
        </Field>
        <Field label="Unit of measure" required>
          <RecordSelect value={unitId} onChange={setUnitId} options={unitOptions} placeholder={unitOptions.length ? "Choose a unit…" : "Add a unit first"} />
        </Field>
        <Field label="Category">
          <RecordSelect value={categoryId} onChange={setCategoryId} options={categoryOptions} noneLabel="No category" />
        </Field>
        <Field label="Reorder level" hint={tracks ? "Notify inventory staff when stock falls to this level." : "Only for products that track stock."}>
          <Input inputMode="decimal" value={reorderLevel} disabled={!tracks} onChange={(event) => setReorderLevel(event.target.value)} />
        </Field>
        <Field label="Description" className="sm:col-span-2">
          <Textarea rows={2} value={description} maxLength={4000} onChange={(event) => setDescription(event.target.value)} />
        </Field>
        <CheckboxField
          label="Track stock levels"
          hint={productType === "inventory" ? "Stock in and out is recorded for this product." : "Only stocked items can track inventory."}
          checked={tracks}
          disabled={productType !== "inventory"}
          onChange={setTracksInventory}
        />
        <CheckboxField label="Active" hint="Inactive products cannot be used on new documents." checked={isActive} onChange={setIsActive} />
      </div>
    </FormDialog>
  );
}
