import { z } from "zod";

export const customerSchema = z.object({
  name: z.string().trim().min(1, "Enter a customer name.").max(200, "Use 200 characters or fewer."),
  contact_person: z.string().trim().max(200, "Use 200 characters or fewer."),
  email: z.string().trim().max(320, "Use 320 characters or fewer.").refine(
    (value) => value === "" || /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value),
    "Enter a valid email address.",
  ),
  phone: z.string().trim().max(50, "Use 50 characters or fewer."),
  billing_address: z.string().trim().max(2000, "Use 2,000 characters or fewer."),
  shipping_address: z.string().trim().max(2000, "Use 2,000 characters or fewer."),
  tax_id: z.string().trim().max(100, "Use 100 characters or fewer."),
  registration_number: z.string().trim().max(100, "Use 100 characters or fewer."),
  notes: z.string().trim().max(4000, "Use 4,000 characters or fewer."),
});

export type CustomerFormValues = z.input<typeof customerSchema>;

export const emptyCustomerForm: CustomerFormValues = {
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
