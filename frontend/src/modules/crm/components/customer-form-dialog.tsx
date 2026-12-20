"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";

import { FormActions, SelectField, TextInput } from "@/components/forms";
import { Alert } from "@/components/ui/alert";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { toast } from "@/components/ui/sonner";

import { useCreateCustomer } from "../api";
import { customerSchema, segmentOptions, type CustomerFormValues } from "../schema";

const defaults: CustomerFormValues = {
  name: "",
  contact: "",
  email: "",
  phone: "",
  city: "",
  segment: "Mid-market",
};

export function CustomerFormDialog({
  open,
  onOpenChange,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const createCustomer = useCreateCustomer();
  const { control, handleSubmit, reset, formState } = useForm<CustomerFormValues>({
    resolver: zodResolver(customerSchema),
    defaultValues: defaults,
  });

  function close() {
    onOpenChange(false);
    reset(defaults);
    createCustomer.reset();
  }

  async function onSubmit(values: CustomerFormValues) {
    try {
      const customer = await createCustomer.mutateAsync(values);
      toast.success("Customer added", { description: customer.name });
      close();
    } catch {
      // The inline alert below shows the failure; the form keeps its values.
    }
  }

  return (
    <Dialog open={open} onOpenChange={(next) => (formState.isSubmitting ? undefined : next ? onOpenChange(true) : close())}>
      <DialogContent className="max-w-xl">
        <DialogHeader>
          <DialogTitle>Add customer</DialogTitle>
          <DialogDescription>Customers can be invoiced and appear in sales orders.</DialogDescription>
        </DialogHeader>
        <form onSubmit={handleSubmit(onSubmit)} noValidate className="grid gap-4">
          {createCustomer.isError ? (
            <Alert tone="danger" title="The customer wasn't saved">
              Please try again.
            </Alert>
          ) : null}
          <div className="grid gap-4 sm:grid-cols-2">
            <TextInput control={control} name="name" label="Company name" required autoComplete="organization" className="sm:col-span-2" />
            <TextInput control={control} name="contact" label="Contact name" required autoComplete="name" />
            <TextInput control={control} name="email" label="Email" type="email" required autoComplete="email" />
            <TextInput control={control} name="phone" label="Phone" type="tel" autoComplete="tel" />
            <TextInput control={control} name="city" label="City" autoComplete="address-level2" />
            <SelectField control={control} name="segment" label="Segment" options={segmentOptions} required />
          </div>
          <FormActions submitLabel="Add customer" isSubmitting={formState.isSubmitting} onCancel={close} className="pt-2" />
        </form>
      </DialogContent>
    </Dialog>
  );
}
