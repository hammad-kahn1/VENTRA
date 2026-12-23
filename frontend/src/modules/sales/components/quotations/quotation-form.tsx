"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { Plus, Trash2 } from "lucide-react";
import { useRouter } from "next/navigation";
import { Controller, useFieldArray, useForm, useWatch } from "react-hook-form";

import { DatePicker, FormActions, FormField, SelectField, TextareaField } from "@/components/forms";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { toast } from "@/components/ui/sonner";
import { errorMessage, toMoneyString, toNumber, toQuantityString } from "@/lib/api";
import { formatCurrency } from "@/lib/utils";

import { useCustomerLookup, useSaveQuotation } from "../../api";
import {
  nullIfBlank,
  quotationSchema,
  toIsoDate,
  type QuotationFormInput,
  type QuotationFormValues,
} from "../../schemas";
import type { Quotation } from "../../types";
import { ProductPicker } from "./product-picker";

const emptyLine = { product_id: "", quantity: 1, unit_price: 0 };

function toFormValues(quotation: Quotation | undefined, customerId: string | undefined): QuotationFormInput {
  if (!quotation) return { customer_id: customerId ?? "", valid_until: undefined, notes: "", lines: [emptyLine] };
  return {
    customer_id: quotation.customer_id,
    valid_until: quotation.valid_until ? new Date(`${quotation.valid_until}T00:00:00`) : undefined,
    notes: quotation.notes ?? "",
    lines: quotation.lines.map((line) => ({
      product_id: line.product_id,
      quantity: toNumber(line.quantity),
      unit_price: toNumber(line.unit_price),
    })),
  };
}

interface QuotationFormProps {
  /** Edit this draft; leave empty to create a quotation. */
  quotation?: Quotation;
  /** Pre-selects a customer, e.g. when starting from a customer's page. */
  customerId?: string;
}

export function QuotationForm({ quotation, customerId }: QuotationFormProps) {
  const router = useRouter();
  const save = useSaveQuotation();
  const customers = useCustomerLookup();
  const editing = Boolean(quotation);

  const { control, handleSubmit, formState } = useForm<QuotationFormInput, unknown, QuotationFormValues>({
    resolver: zodResolver(quotationSchema),
    defaultValues: toFormValues(quotation, customerId),
  });
  const { fields, append, remove } = useFieldArray({ control, name: "lines" });
  const lines = useWatch({ control, name: "lines" });
  const total = (lines ?? []).reduce((sum, line) => sum + toNumber(line?.quantity as number) * toNumber(line?.unit_price as number), 0);

  // Inactive customers can't receive new quotations, but a draft may already belong to one.
  const customerOptions = (customers.data ?? [])
    .filter((customer) => customer.is_active || customer.id === quotation?.customer_id)
    .map((customer) => ({ value: customer.id, label: customer.name }));

  async function onSubmit(values: QuotationFormValues) {
    try {
      const saved = await save.mutateAsync({
        id: quotation?.id,
        values: {
          customer_id: values.customer_id,
          valid_until: values.valid_until ? toIsoDate(values.valid_until) : null,
          notes: nullIfBlank(values.notes),
          lines: values.lines.map((line) => ({
            product_id: line.product_id,
            quantity: toQuantityString(line.quantity),
            unit_price: toMoneyString(line.unit_price),
          })),
        },
      });
      toast.success(editing ? "Quotation updated" : "Quotation created", { description: saved.quote_number });
      router.push(`/sales/quotations/${saved.id}`);
    } catch (error) {
      toast.error("The quotation wasn't saved", { description: errorMessage(error) });
    }
  }

  const linesError = formState.errors.lines?.message ?? formState.errors.lines?.root?.message;

  return (
    <form onSubmit={handleSubmit(onSubmit)} noValidate className="space-y-6">
      {save.isError ? (
        <Alert tone="danger" title="Not saved">
          {errorMessage(save.error)}
        </Alert>
      ) : null}

      <Card>
        <CardHeader>
          <CardTitle>Details</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-4 md:grid-cols-2">
          <SelectField
            control={control}
            name="customer_id"
            label="Customer"
            required
            options={customerOptions}
            placeholder={customers.isPending ? "Loading customers…" : "Choose a customer"}
            disabled={customers.isPending}
            hint={
              customers.isError
                ? "Customers couldn't be loaded. Refresh the page to try again."
                : customers.data?.length === 100
                  ? "Showing the first 100 customers by name."
                  : undefined
            }
          />
          <DatePicker control={control} name="valid_until" label="Valid until" hint="Leave empty for no expiry." />
          <TextareaField
            control={control}
            name="notes"
            label="Notes"
            rows={3}
            className="md:col-span-2"
            hint="Shown on the quotation, e.g. delivery terms."
          />
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="flex-row items-center justify-between gap-4">
          <CardTitle>Line items</CardTitle>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => append(emptyLine)}
            disabled={fields.length >= 100}
          >
            <Plus aria-hidden />
            Add line
          </Button>
        </CardHeader>
        <CardContent className="space-y-3">
          {fields.map((field, index) => {
            const line = lines?.[index];
            const amount = toNumber(line?.quantity as number) * toNumber(line?.unit_price as number);
            return (
              <fieldset
                key={field.id}
                className="grid gap-3 rounded-lg border border-border p-3 sm:grid-cols-[minmax(0,1fr)_6.5rem_8rem_7rem_auto] sm:items-start"
              >
                <legend className="sr-only">Line {index + 1}</legend>
                <Controller
                  control={control}
                  name={`lines.${index}.product_id`}
                  render={({ field: productField, fieldState }) => (
                    <FormField label="Product" required error={fieldState.error?.message}>
                      {(controlProps) => (
                        <ProductPicker
                          id={controlProps.id}
                          label={`Product for line ${index + 1}`}
                          value={productField.value}
                          onChange={productField.onChange}
                          onBlur={productField.onBlur}
                          invalid={Boolean(fieldState.error)}
                          describedBy={controlProps["aria-describedby"]}
                        />
                      )}
                    </FormField>
                  )}
                />
                <Controller
                  control={control}
                  name={`lines.${index}.quantity`}
                  render={({ field: qtyField, fieldState }) => (
                    <FormField label="Qty" required error={fieldState.error?.message}>
                      {(controlProps) => (
                        <Input
                          {...controlProps}
                          type="number"
                          inputMode="decimal"
                          min={0}
                          step="any"
                          name={qtyField.name}
                          ref={qtyField.ref}
                          value={qtyField.value as number | string}
                          onChange={qtyField.onChange}
                          onBlur={qtyField.onBlur}
                          className="text-right tabular-nums"
                        />
                      )}
                    </FormField>
                  )}
                />
                <Controller
                  control={control}
                  name={`lines.${index}.unit_price`}
                  render={({ field: priceField, fieldState }) => (
                    <FormField label="Unit price" required error={fieldState.error?.message}>
                      {(controlProps) => (
                        <Input
                          {...controlProps}
                          type="number"
                          inputMode="decimal"
                          min={0}
                          step="0.01"
                          name={priceField.name}
                          ref={priceField.ref}
                          value={priceField.value as number | string}
                          onChange={priceField.onChange}
                          onBlur={priceField.onBlur}
                          className="text-right tabular-nums"
                        />
                      )}
                    </FormField>
                  )}
                />
                <div className="flex flex-col gap-1.5">
                  <span className="text-sm font-medium text-foreground">Amount</span>
                  <output className="flex h-9 items-center justify-end text-sm font-medium tabular-nums" aria-live="polite">
                    {formatCurrency(Number.isFinite(amount) ? amount : 0)}
                  </output>
                </div>
                <div className="flex sm:pt-6">
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon"
                    aria-label={`Remove line ${index + 1}`}
                    disabled={fields.length === 1}
                    onClick={() => remove(index)}
                    className="text-muted-foreground hover:text-danger"
                  >
                    <Trash2 aria-hidden />
                  </Button>
                </div>
              </fieldset>
            );
          })}
          {linesError ? (
            <p role="alert" className="text-sm font-medium text-danger">
              {linesError}
            </p>
          ) : null}
          <div className="flex items-center justify-end gap-6 border-t border-border pt-4">
            <span className="text-sm text-muted-foreground">Total</span>
            <span className="text-xl font-semibold tabular-nums" aria-live="polite">
              {formatCurrency(Number.isFinite(total) ? total : 0)}
            </span>
          </div>
          <p className="text-xs text-muted-foreground">
            Discounts and tax aren&apos;t supported by VENTRA yet; enter the final unit price.
          </p>
        </CardContent>
      </Card>

      <FormActions
        submitLabel={editing ? "Save changes" : "Create quotation"}
        isSubmitting={formState.isSubmitting}
        onCancel={() => router.back()}
      />
    </form>
  );
}
