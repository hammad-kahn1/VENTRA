export interface Customer {
  id: string;
  name: string;
  contact_person: string | null;
  email: string | null;
  phone: string | null;
  billing_address: string | null;
  shipping_address: string | null;
  tax_id: string | null;
  registration_number: string | null;
  notes: string | null;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface Product {
  id: string;
  sku: string;
  name: string;
  product_type: "inventory" | "non_inventory" | "service";
  is_active: boolean;
  unit_id: string;
}

export type QuotationStatus = "draft" | "sent" | "accepted" | "rejected" | "expired";
export type SalesOrderStatus = "pending" | "confirmed" | "cancelled" | "completed";

export interface SalesLine {
  line_number: number;
  product_id: string;
  quantity: string | number;
  unit_price: string | number;
  line_total: string | number;
}

export interface Quotation {
  id: string;
  quote_number: string;
  customer_id: string;
  status: QuotationStatus;
  valid_until: string | null;
  notes: string | null;
  total_amount: string | number;
  lines: SalesLine[];
  created_at: string;
  updated_at: string;
}

export interface SalesOrder {
  id: string;
  order_number: string;
  quotation_id: string;
  customer_id: string;
  status: SalesOrderStatus;
  total_amount: string | number;
  lines: SalesLine[];
  created_at: string;
  updated_at: string;
}

export interface CustomerInput {
  name: string;
  contact_person: string | null;
  email: string | null;
  phone: string | null;
  billing_address: string | null;
  shipping_address: string | null;
  tax_id: string | null;
  registration_number: string | null;
  notes: string | null;
}

export interface QuotationInput {
  customer_id: string;
  valid_until: string | null;
  notes: string | null;
  lines: { product_id: string; quantity: number; unit_price: number }[];
}
