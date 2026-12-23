"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useEffect } from "react";
import { useForm } from "react-hook-form";

import { FormActions, TextareaField, TextInput } from "@/components/forms";
import { FormDrawer } from "@/components/shared/form-drawer";
import { Alert } from "@/components/ui/alert";
import { toast } from "@/components/ui/sonner";
import { errorMessage } from "@/lib/api";

import { useSaveCustomer } from "../../api";
import { customerSchema, nullIfBlank, type CustomerFormValues } from "../../schemas";
import type { Customer } from "../../types";

const blank: CustomerFormValues = {
  name: "",
  contact_person: "",
  email: "",
  phone: "",
  billing_address: "",
  shipping_address: "",
  tax_id: "",
  registration_number: "",
  notes: "",
};

function toFormValues(customer: Customer | null | undefined): CustomerFormValues {
  if (!customer) return blank;
  return {
    name: customer.name,
    contact_person: customer.contact_person ?? "",
    email: customer.email ?? "",
    phone: customer.phone ?? "",
    billing_address: customer.billing_address ?? "",
    shipping_address: customer.shipping_address ?? "",
    tax_id: customer.tax_id ?? "",
    registration_number: customer.registration_number ?? "",
    notes: customer.notes ?? "",
  };
}

interface CustomerFormDrawerProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** Edit this customer; leave empty to create one. */
  customer?: Customer | null;
  onSaved?: (customer: Customer) => void;
}

export function CustomerFormDrawer({ open, onOpenChange, customer, onSaved }: CustomerFormDrawerProps) {
  const save = useSaveCustomer();
  const editing = Boolean(customer);
  const { control, handleSubmit, reset, formState } = useForm<CustomerFormValues>({
    resolver: zodResolver(customerSchema),
    defaultValues: toFormValues(customer),
  });

  // Load the chosen customer each time the drawer opens.
  useEffect(() => {
    if (open) {
      reset(toFormValues(customer));
      save.reset();
    }
    // `save` is stable enough; resetting it on every render would clear errors.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, customer, reset]);

  async function onSubmit(values: CustomerFormValues) {
    try {
      const saved = await save.mutateAsync({
        id: customer?.id,
        values: {
          name: values.name.trim(),
          contact_person: nullIfBlank(values.contact_person),
          email: nullIfBlank(values.email)?.toLowerCase() ?? null,
          phone: nullIfBlank(values.phone),
          billing_address: nullIfBlank(values.billing_address),
          shipping_address: nullIfBlank(values.shipping_address),
          tax_id: nullIfBlank(values.tax_id),
          registration_number: nullIfBlank(values.registration_number),
          notes: nullIfBlank(values.notes),
        },
      });
      toast.success(editing ? "Customer updated" : "Customer added", { description: saved.name });
      onOpenChange(false);
      onSaved?.(saved);
    } catch (error) {
      toast.error(editing ? "The customer wasn't updated" : "The customer wasn't added", {
        description: errorMessage(error),
      });
    }
  }

  return (
    <FormDrawer
      open={open}
      onOpenChange={onOpenChange}
      busy={formState.isSubmitting}
      title={editing ? `Edit ${customer?.name}` : "Add customer"}
      description="Customers can be quoted, sold to and invoiced."
    >
      <form onSubmit={handleSubmit(onSubmit)} noValidate className="flex flex-1 flex-col gap-4">
        {save.isError ? (
          <Alert tone="danger" title="Not saved">
            {errorMessage(save.error)}
          </Alert>
        ) : null}
        <TextInput control={control} name="name" label="Customer name" required autoComplete="organization" />
        <div className="grid gap-4 sm:grid-cols-2">
          <TextInput control={control} name="contact_person" label="Contact person" autoComplete="name" />
          <TextInput control={control} name="phone" label="Phone" type="tel" autoComplete="tel" />
        </div>
        <TextInput control={control} name="email" label="Email" type="email" autoComplete="email" />
        <TextareaField control={control} name="billing_address" label="Billing address" rows={3} />
        <TextareaField control={control} name="shipping_address" label="Shipping address" rows={3} />
        <div className="grid gap-4 sm:grid-cols-2">
          <TextInput control={control} name="tax_id" label="Tax ID" />
          <TextInput control={control} name="registration_number" label="Registration number" />
        </div>
        <TextareaField control={control} name="notes" label="Notes" rows={3} />
        <FormActions
          submitLabel={editing ? "Save changes" : "Add customer"}
          isSubmitting={formState.isSubmitting}
          onCancel={() => onOpenChange(false)}
          className="mt-auto border-t border-border pt-4"
        />
      </form>
    </FormDrawer>
  );
}
