import { z } from "zod";

import { emailSchema, optionalText, requiredText } from "@/lib/validations/common";

export const customerSchema = z.object({
  name: requiredText("Company name", 120),
  contact: requiredText("Contact name", 80),
  email: emailSchema,
  phone: optionalText("Phone", 30),
  city: optionalText("City", 80),
  segment: z.enum(["Enterprise", "Mid-market", "Small business"], { error: "Choose a segment." }),
});

export type CustomerFormValues = z.infer<typeof customerSchema>;

export const segmentOptions = [
  { value: "Enterprise", label: "Enterprise" },
  { value: "Mid-market", label: "Mid-market" },
  { value: "Small business", label: "Small business" },
];
