export type CustomerStatus = "Active" | "Inactive";

export interface Customer extends Record<string, unknown> {
  id: string;
  name: string;
  contact: string;
  email: string;
  phone: string;
  city: string;
  segment: "Enterprise" | "Mid-market" | "Small business";
  balance: number;
  status: CustomerStatus;
  since: string;
}
