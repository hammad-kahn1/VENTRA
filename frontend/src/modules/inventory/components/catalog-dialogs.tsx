"use client";

import { useState } from "react";

import { Field } from "@/components/shared/field";
import { FormDialog } from "@/components/shared/form-dialog";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { errorMessage } from "@/hooks/use-action";
import { apiFetch } from "@/lib/api/client";
import type { ProductCategory, Unit } from "@/lib/api/types";

import { CheckboxField } from "./product-form-dialog";

export function CategoryFormDialog({
  open,
  category,
  onOpenChange,
  onSaved,
}: {
  open: boolean;
  category: ProductCategory | null;
  onOpenChange: (open: boolean) => void;
  onSaved: (category: ProductCategory) => void;
}) {
  const [name, setName] = useState(category?.name ?? "");
  const [description, setDescription] = useState(category?.description ?? "");
  const [isActive, setIsActive] = useState(category?.is_active ?? true);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  async function submit() {
    setError("");
    if (!name.trim()) return setError("Enter the category name.");
    setSaving(true);
    try {
      const saved = await apiFetch<ProductCategory>(category ? `product-categories/${category.id}` : "product-categories", {
        method: category ? "PUT" : "POST",
        body: { name: name.trim(), description: description.trim() || null, is_active: isActive },
      });
      onSaved(saved);
    } catch (cause) {
      setError(errorMessage(cause, "The category could not be saved."));
    } finally {
      setSaving(false);
    }
  }

  return (
    <FormDialog
      open={open}
      onOpenChange={onOpenChange}
      title={category ? `Edit ${category.name}` : "Add category"}
      description="Categories group products for browsing and reporting."
      submitLabel={category ? "Save category" : "Add category"}
      submitting={saving}
      error={error}
      onSubmit={submit}
    >
      <div className="grid gap-4">
        <Field label="Name" required>
          <Input value={name} maxLength={120} onChange={(event) => setName(event.target.value)} autoFocus />
        </Field>
        <Field label="Description">
          <Textarea rows={2} value={description} maxLength={2000} onChange={(event) => setDescription(event.target.value)} />
        </Field>
        <CheckboxField label="Active" checked={isActive} onChange={setIsActive} />
      </div>
    </FormDialog>
  );
}

export function UnitFormDialog({
  open,
  unit,
  onOpenChange,
  onSaved,
}: {
  open: boolean;
  unit: Unit | null;
  onOpenChange: (open: boolean) => void;
  onSaved: (unit: Unit) => void;
}) {
  const [code, setCode] = useState(unit?.code ?? "");
  const [name, setName] = useState(unit?.name ?? "");
  const [symbol, setSymbol] = useState(unit?.symbol ?? "");
  const [description, setDescription] = useState(unit?.description ?? "");
  const [isActive, setIsActive] = useState(unit?.is_active ?? true);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  async function submit() {
    setError("");
    if (!code.trim()) return setError("Enter a short code, such as EA or KG.");
    if (!name.trim()) return setError("Enter the unit name.");
    setSaving(true);
    try {
      const saved = await apiFetch<Unit>(unit ? `units/${unit.id}` : "units", {
        method: unit ? "PUT" : "POST",
        body: {
          code: code.trim(),
          name: name.trim(),
          symbol: symbol.trim() || null,
          description: description.trim() || null,
          is_active: isActive,
        },
      });
      onSaved(saved);
    } catch (cause) {
      setError(errorMessage(cause, "The unit could not be saved."));
    } finally {
      setSaving(false);
    }
  }

  return (
    <FormDialog
      open={open}
      onOpenChange={onOpenChange}
      title={unit ? `Edit ${unit.name}` : "Add unit of measure"}
      description="Units describe how a product is counted, such as each, box or kilogram."
      submitLabel={unit ? "Save unit" : "Add unit"}
      submitting={saving}
      error={error}
      onSubmit={submit}
    >
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Code" required hint="Unique, stored in upper case.">
          <Input value={code} maxLength={16} onChange={(event) => setCode(event.target.value)} autoFocus />
        </Field>
        <Field label="Name" required>
          <Input value={name} maxLength={80} onChange={(event) => setName(event.target.value)} />
        </Field>
        <Field label="Symbol">
          <Input value={symbol} maxLength={16} onChange={(event) => setSymbol(event.target.value)} />
        </Field>
        <div className="flex items-end pb-2">
          <CheckboxField label="Active" checked={isActive} onChange={setIsActive} />
        </div>
        <Field label="Description" className="sm:col-span-2">
          <Textarea rows={2} value={description} maxLength={2000} onChange={(event) => setDescription(event.target.value)} />
        </Field>
      </div>
    </FormDialog>
  );
}
