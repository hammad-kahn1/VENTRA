import { z } from "zod";

import { optionalText } from "@/lib/validations/common";

export const salesOrderSchema = z
  .object({
    customerId: z.string().min(1, "Choose a customer."),
    reference: optionalText("Customer reference", 60),
    orderDate: z.date({ error: "Choose the order date." }),
    deliveryDate: z.date().optional(),
    priority: z.enum(["low", "normal", "high"], { error: "Choose a priority." }),
    notes: optionalText("Notes", 500),
  })
  .refine((value) => !value.deliveryDate || value.deliveryDate >= value.orderDate, {
    path: ["deliveryDate"],
    message: "Delivery date can't be before the order date.",
  });

export type SalesOrderFormInput = z.input<typeof salesOrderSchema>;
export type SalesOrderFormValues = z.output<typeof salesOrderSchema>;

export const demoCustomers = [
  { value: "c-northwind", label: "Northwind Traders" },
  { value: "c-contoso", label: "Contoso Ltd" },
  { value: "c-fabrikam", label: "Fabrikam Inc" },
  { value: "c-adventure", label: "Adventure Works" },
  { value: "c-litware", label: "Litware Partners" },
];

export const priorityOptions = [
  { value: "low", label: "Low" },
  { value: "normal", label: "Normal" },
  { value: "high", label: "High" },
];
