import { z } from "zod";

import { emailSchema, optionalText, requiredText } from "@/lib/validations/common";

export const companyProfileSchema = z.object({
  legalName: requiredText("Legal name", 160),
  tradingName: optionalText("Trading name", 160),
  taxId: optionalText("Tax ID", 40),
  email: emailSchema,
  phone: optionalText("Phone", 30),
  currency: z.enum(["USD", "EUR", "GBP", "PKR", "AED"], { error: "Choose a currency." }),
  fiscalYearStart: z.date({ error: "Choose the first day of your fiscal year." }),
  address: optionalText("Address", 400),
});

export type CompanyProfileValues = z.infer<typeof companyProfileSchema>;

export const currencyOptions = [
  { value: "USD", label: "US Dollar (USD)" },
  { value: "EUR", label: "Euro (EUR)" },
  { value: "GBP", label: "British Pound (GBP)" },
  { value: "PKR", label: "Pakistani Rupee (PKR)" },
  { value: "AED", label: "UAE Dirham (AED)" },
];

export const profileSchema = z.object({
  fullName: requiredText("Full name", 120),
  email: emailSchema,
  jobTitle: optionalText("Job title", 80),
});

export type ProfileValues = z.infer<typeof profileSchema>;
