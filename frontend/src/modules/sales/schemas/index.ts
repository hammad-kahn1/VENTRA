import { format } from "date-fns";
import { z } from "zod";

import { formatCurrency } from "@/lib/utils";
import { optionalText, requiredText } from "@/lib/validations/common";

/* Limits mirror backend/app/schemas so errors appear inline instead of as a 422. */

/** Date → "YYYY-MM-DD" in the user's own time zone. */
export const toIsoDate = (date: Date) => format(date, "yyyy-MM-dd");

/** Today at midnight, local time. */
export function today(): Date {
  const now = new Date();
  return new Date(now.getFullYear(), now.getMonth(), now.getDate());
}

/** Empty optional text becomes `null`, as the API expects. */
export const nullIfBlank = (value: string | undefined) => (value && value.trim() !== "" ? value.trim() : null);

// ── Customers ──────────────────────────────────────────────────────────────

export const customerSchema = z.object({
  name: requiredText("Customer name", 200),
  contact_person: optionalText("Contact person", 200),
  email: z
    .string()
    .trim()
    .max(320, "Email must be 320 characters or fewer.")
    .refine((value) => value === "" || z.email().safeParse(value).success, "Enter a valid email address."),
  phone: optionalText("Phone", 50),
  billing_address: optionalText("Billing address", 2000),
  shipping_address: optionalText("Shipping address", 2000),
  tax_id: optionalText("Tax ID", 100),
  registration_number: optionalText("Registration number", 100),
  notes: optionalText("Notes", 4000),
});

export type CustomerFormValues = z.infer<typeof customerSchema>;

// ── Quotations ─────────────────────────────────────────────────────────────

const decimals = (value: number, places: number) => Math.abs(value * 10 ** places - Math.round(value * 10 ** places)) < 1e-6;

export const quotationLineSchema = z.object({
  product_id: z.string().min(1, "Choose a product."),
  quantity: z.coerce
    .number({ error: "Enter a quantity." })
    .gt(0, "Quantity must be more than 0.")
    .max(999_999_999, "Quantity is too large.")
    .refine((value) => decimals(value, 3), "Use at most 3 decimal places."),
  unit_price: z.coerce
    .number({ error: "Enter a price." })
    .min(0, "Price can't be negative.")
    .max(999_999_999_999, "Price is too large.")
    .refine((value) => decimals(value, 2), "Use at most 2 decimal places."),
});

export const quotationSchema = z.object({
  customer_id: z.string().min(1, "Choose a customer."),
  valid_until: z
    .date()
    .optional()
    .refine((value) => !value || value >= today(), "Valid-until can't be in the past."),
  notes: optionalText("Notes", 4000),
  lines: z
    .array(quotationLineSchema)
    .min(1, "Add at least one line.")
    .max(100, "A quotation can have at most 100 lines."),
});

export type QuotationFormInput = z.input<typeof quotationSchema>;
export type QuotationFormValues = z.output<typeof quotationSchema>;

// ── Invoices and payments ──────────────────────────────────────────────────

export const invoiceSchema = z
  .object({
    invoice_date: z.date({ error: "Choose the invoice date." }),
    due_date: z.date({ error: "Choose the due date." }),
  })
  .refine((value) => value.due_date >= value.invoice_date, {
    path: ["due_date"],
    message: "The due date can't be before the invoice date.",
  });

export type InvoiceFormValues = z.infer<typeof invoiceSchema>;

/** Built per invoice, because the amount can't exceed what is still owed. */
export function paymentSchema(outstanding: number) {
  return z.object({
    amount: z.coerce
      .number({ error: "Enter an amount." })
      .gt(0, "The amount must be more than 0.")
      .max(outstanding, `The amount can't exceed the ${formatCurrency(outstanding)} still owed.`)
      .refine((value) => decimals(value, 2), "Use at most 2 decimal places."),
    payment_date: z
      .date({ error: "Choose the payment date." })
      .refine((value) => value <= today(), "The payment date can't be in the future."),
    reference: optionalText("Reference", 120),
  });
}

export type PaymentFormInput = z.input<ReturnType<typeof paymentSchema>>;
export type PaymentFormValues = z.output<ReturnType<typeof paymentSchema>>;
