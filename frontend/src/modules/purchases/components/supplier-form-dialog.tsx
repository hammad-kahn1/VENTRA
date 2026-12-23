"use client";

import { useState } from "react";

import { Field } from "@/components/shared/field";
import { FormDialog } from "@/components/shared/form-dialog";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { errorMessage } from "@/hooks/use-action";
import { apiFetch } from "@/lib/api/client";
import type { Supplier } from "@/lib/api/types";

const FIELDS = ["name", "contact_person", "email", "phone", "address", "tax_id", "registration_number", "notes"] as const;
type Values = Record<(typeof FIELDS)[number], string>;

export function SupplierFormDialog({
  open,
  supplier,
  onOpenChange,
  onSaved,
}: {
  open: boolean;
  supplier: Supplier | null;
  onOpenChange: (open: boolean) => void;
  onSaved: (supplier: Supplier) => void;
}) {
  const [values, setValues] = useState<Values>(() =>
    Object.fromEntries(FIELDS.map((field) => [field, supplier?.[field] ?? ""])) as Values,
  );
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const set = (field: keyof Values) => (event: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) =>
    setValues((current) => ({ ...current, [field]: event.target.value }));

  async function submit() {
    setError("");
    if (!values.name.trim()) return setError("Enter the supplier’s name.");
    if (values.email.trim() && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(values.email.trim())) {
      return setError("Enter a valid email address.");
    }
    setSaving(true);
    try {
      const body = Object.fromEntries(FIELDS.map((field) => [field, values[field].trim() || null]));
      const saved = await apiFetch<Supplier>(supplier ? `suppliers/${supplier.id}` : "suppliers", {
        method: supplier ? "PUT" : "POST",
        body,
      });
      onSaved(saved);
    } catch (cause) {
      setError(errorMessage(cause, "The supplier could not be saved."));
    } finally {
      setSaving(false);
    }
  }

  return (
    <FormDialog
      open={open}
      onOpenChange={onOpenChange}
      title={supplier ? `Edit ${supplier.name}` : "Add supplier"}
      description="Suppliers are business records used on purchase orders and bills."
      submitLabel={supplier ? "Save supplier" : "Add supplier"}
      submitting={saving}
      error={error}
      onSubmit={submit}
      size="lg"
    >
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Supplier name" required className="sm:col-span-2">
          <Input value={values.name} maxLength={200} onChange={set("name")} autoFocus />
        </Field>
        <Field label="Contact person"><Input value={values.contact_person} maxLength={200} onChange={set("contact_person")} /></Field>
        <Field label="Email"><Input type="email" value={values.email} maxLength={320} onChange={set("email")} /></Field>
        <Field label="Phone"><Input value={values.phone} maxLength={50} onChange={set("phone")} /></Field>
        <Field label="Tax ID"><Input value={values.tax_id} maxLength={100} onChange={set("tax_id")} /></Field>
        <Field label="Registration number"><Input value={values.registration_number} maxLength={100} onChange={set("registration_number")} /></Field>
        <Field label="Address" className="sm:col-span-2"><Textarea rows={2} value={values.address} maxLength={2000} onChange={set("address")} /></Field>
        <Field label="Notes" className="sm:col-span-2"><Textarea rows={2} value={values.notes} maxLength={4000} onChange={set("notes")} /></Field>
      </div>
    </FormDialog>
  );
}
