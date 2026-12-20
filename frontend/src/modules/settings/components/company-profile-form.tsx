"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";

import { DatePicker, FormActions, SelectField, TextareaField, TextInput } from "@/components/forms";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import { toast } from "@/components/ui/sonner";
import { delay } from "@/lib/api";

import { companyProfileSchema, currencyOptions, type CompanyProfileValues } from "../schema";

const savedProfile: CompanyProfileValues = {
  legalName: "VENTRA Demo Holdings LLC",
  tradingName: "VENTRA Demo",
  taxId: "US-84-2210937",
  email: "finance@ventra-demo.example",
  phone: "+1 206 555 0100",
  currency: "USD",
  fiscalYearStart: new Date(2026, 0, 1),
  address: "400 Pine Street, Suite 1200\nSeattle, WA 98101",
};

export function CompanyProfileForm() {
  const { control, handleSubmit, reset, formState } = useForm<CompanyProfileValues>({
    resolver: zodResolver(companyProfileSchema),
    defaultValues: savedProfile,
  });

  async function onSubmit(values: CompanyProfileValues) {
    // Replaced by PUT /company-profile once settings are connected.
    await delay(900);
    reset(values);
    toast.success("Company profile saved");
  }

  return (
    <Card>
      <form onSubmit={handleSubmit(onSubmit)} noValidate>
        <CardHeader>
          <div>
            <CardTitle>Company profile</CardTitle>
            <CardDescription>Shown on invoices, purchase orders and reports.</CardDescription>
          </div>
        </CardHeader>
        <CardContent className="grid gap-5 md:grid-cols-2">
          <TextInput control={control} name="legalName" label="Legal name" required autoComplete="organization" />
          <TextInput control={control} name="tradingName" label="Trading name" hint="Optional. The name customers know you by." />
          <TextInput control={control} name="taxId" label="Tax ID" />
          <TextInput control={control} name="email" label="Billing email" type="email" required autoComplete="email" />
          <TextInput control={control} name="phone" label="Phone" type="tel" autoComplete="tel" />
          <SelectField control={control} name="currency" label="Base currency" options={currencyOptions} required />
          <DatePicker control={control} name="fiscalYearStart" label="Fiscal year starts" required />
          <TextareaField control={control} name="address" label="Registered address" rows={3} className="md:col-span-2" />
        </CardContent>
        <CardFooter className="flex-col-reverse items-stretch justify-between gap-3 sm:flex-row sm:items-center">
          <p className="text-xs text-muted-foreground" aria-live="polite">
            {formState.isDirty ? "You have unsaved changes." : "All changes saved."}
          </p>
          <div className="flex flex-col-reverse gap-2 sm:flex-row">
            <Button
              variant="outline"
              disabled={!formState.isDirty || formState.isSubmitting}
              onClick={() => reset()}
            >
              Discard changes
            </Button>
            <FormActions
              submitLabel="Save changes"
              isSubmitting={formState.isSubmitting}
              submitDisabled={!formState.isDirty}
            />
          </div>
        </CardFooter>
      </form>
    </Card>
  );
}
