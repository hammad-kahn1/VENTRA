"use client";

import { useState } from "react";

import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { ApiError, apiFetch } from "@/lib/api/client";

import { customerSchema, emptyCustomerForm, type CustomerFormValues } from "../schema";
import type { Customer } from "@/lib/api/types";

interface CustomerFormDialogProps {
  open: boolean;
  customer: Customer | null;
  onOpenChange: (open: boolean) => void;
  onSaved: (customer: Customer) => void;
}

export function CustomerFormDialog({ open, customer, onOpenChange, onSaved }: CustomerFormDialogProps) {
  const [values, setValues] = useState<CustomerFormValues>(() => customer ? {
    name: customer.name,
    contact_person: customer.contact_person ?? "",
    email: customer.email ?? "",
    phone: customer.phone ?? "",
    billing_address: customer.billing_address ?? "",
    shipping_address: customer.shipping_address ?? "",
    tax_id: customer.tax_id ?? "",
    registration_number: customer.registration_number ?? "",
    notes: customer.notes ?? "",
  } : emptyCustomerForm);
  const [error, setError] = useState("");
  const [fieldError, setFieldError] = useState("");
  const [saving, setSaving] = useState(false);

  function update<K extends keyof CustomerFormValues>(key: K, value: CustomerFormValues[K]) {
    setValues((current) => ({ ...current, [key]: value }));
  }

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    const parsed = customerSchema.safeParse(values);
    if (!parsed.success) {
      setFieldError(parsed.error.issues[0]?.message ?? "Check the customer details.");
      return;
    }
    setFieldError("");
    const clean = parsed.data;
    const body: Omit<Customer, "id" | "is_active" | "created_at" | "updated_at"> = {
      name: clean.name,
      contact_person: clean.contact_person || null,
      email: clean.email || null,
      phone: clean.phone || null,
      billing_address: clean.billing_address || null,
      shipping_address: clean.shipping_address || null,
      tax_id: clean.tax_id || null,
      registration_number: clean.registration_number || null,
      notes: clean.notes || null,
    };
    setSaving(true);
    try {
      const saved = await apiFetch<Customer>(customer ? `customers/${customer.id}` : "customers", {
        method: customer ? "PUT" : "POST",
        body,
      });
      onSaved(saved);
      onOpenChange(false);
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : "Customer details could not be saved.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <Dialog open={open} onOpenChange={(next) => (saving ? undefined : onOpenChange(next))}>
      <DialogContent className="max-h-[90vh] max-w-2xl overflow-y-auto">
        <DialogHeader>
          <DialogTitle>{customer ? "Edit customer" : "Add customer"}</DialogTitle>
          <DialogDescription>Maintain the customer record used by quotations and sales orders.</DialogDescription>
        </DialogHeader>
        <form className="grid gap-4" onSubmit={submit} noValidate>
          {error ? <Alert tone="danger" title="Customer could not be saved">{error}</Alert> : null}
          {fieldError ? <p className="text-sm text-danger" role="alert">{fieldError}</p> : null}
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Customer name" className="sm:col-span-2">
              <Input autoComplete="organization" maxLength={200} required value={values.name} onChange={(e) => update("name", e.target.value)} />
            </Field>
            <Field label="Contact person">
              <Input autoComplete="name" maxLength={200} value={values.contact_person} onChange={(e) => update("contact_person", e.target.value)} />
            </Field>
            <Field label="Email">
              <Input type="email" autoComplete="email" maxLength={320} value={values.email} onChange={(e) => update("email", e.target.value)} />
            </Field>
            <Field label="Phone">
              <Input type="tel" autoComplete="tel" maxLength={50} value={values.phone} onChange={(e) => update("phone", e.target.value)} />
            </Field>
            <Field label="Tax ID">
              <Input maxLength={100} value={values.tax_id} onChange={(e) => update("tax_id", e.target.value)} />
            </Field>
            <Field label="Registration number">
              <Input maxLength={100} value={values.registration_number} onChange={(e) => update("registration_number", e.target.value)} />
            </Field>
            <Field label="Billing address" className="sm:col-span-2">
              <Textarea rows={2} maxLength={2000} value={values.billing_address} onChange={(e) => update("billing_address", e.target.value)} />
            </Field>
            <Field label="Shipping address" className="sm:col-span-2">
              <Textarea rows={2} maxLength={2000} value={values.shipping_address} onChange={(e) => update("shipping_address", e.target.value)} />
            </Field>
            <Field label="Notes" className="sm:col-span-2">
              <Textarea rows={3} maxLength={4000} value={values.notes} onChange={(e) => update("notes", e.target.value)} />
            </Field>
          </div>
          <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
            <Button type="button" variant="outline" disabled={saving} onClick={() => onOpenChange(false)}>Cancel</Button>
            <Button type="submit" loading={saving}>{customer ? "Save changes" : "Add customer"}</Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function Field({ label, className, children }: { label: string; className?: string; children: React.ReactNode }) {
  return <label className={className}><span className="mb-1.5 block text-sm font-medium">{label}</span>{children}</label>;
}
