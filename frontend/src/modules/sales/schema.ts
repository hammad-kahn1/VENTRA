import { z } from "zod";

export const quotationSchema = z.object({
  customer_id: z.string().min(1, "Choose an active customer."),
  valid_until: z.string().refine((value) => {
    if (value === "") return true;
    if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
    const timestamp = Date.parse(`${value}T00:00:00.000Z`);
    return Number.isFinite(timestamp) && new Date(timestamp).toISOString().slice(0, 10) === value;
  }, "Enter a valid date."),
  notes: z.string().trim().max(4000, "Use 4,000 characters or fewer."),
  lines: z.array(z.object({
    product_id: z.string().min(1, "Choose a product."),
    quantity: z.string().trim()
      .regex(/^\d+(?:\.\d{1,3})?$/, "Use up to 3 decimal places for quantity.")
      .transform(Number)
      .pipe(z.number().positive("Enter a quantity greater than zero.").max(999_999_999.999)),
    unit_price: z.string().trim()
      .regex(/^\d+(?:\.\d{1,2})?$/, "Use up to 2 decimal places for price.")
      .transform(Number)
      .pipe(z.number().min(0, "Price cannot be negative.").max(999_999_999_999.99)),
  })).min(1, "Add at least one line item.").max(100, "A quotation can have at most 100 lines."),
});

export type QuotationFormValues = z.input<typeof quotationSchema>;

export const emptyQuotationForm: QuotationFormValues = {
  customer_id: "",
  valid_until: "",
  notes: "",
  lines: [{ product_id: "", quantity: "1", unit_price: "0" }],
};
