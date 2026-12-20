/**
 * Shapes returned by the VENTRA API for the Sales module.
 * Mirrors backend/app/schemas/{customer,sales,invoicing,catalog}.py.
 * Decimal fields arrive as strings; convert with `toNumber` from "@/lib/api".
 */
import type { DecimalString } from "@/lib/api";

/** UUID */
type Id = string;
/** ISO date, YYYY-MM-DD */
type IsoDate = string;
/** ISO date-time */
type IsoDateTime = string;

export interface CustomerFields {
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

export interface Customer extends CustomerFields {
  id: Id;
  is_active: boolean;
  created_at: IsoDateTime;
  updated_at: IsoDateTime;
}

export type QuotationStatus = "draft" | "sent" | "accepted" | "rejected" | "expired";
export type SalesOrderStatus = "pending" | "confirmed" | "cancelled" | "completed";
export type InvoiceStatus = "draft" | "issued" | "partially_paid" | "paid" | "cancelled";

export interface SalesLine {
  line_number: number;
  product_id: Id;
  quantity: DecimalString;
  unit_price: DecimalString;
  line_total: DecimalString;
}

export interface SalesLineInput {
  product_id: Id;
  quantity: DecimalString;
  unit_price: DecimalString;
}

export interface Quotation {
  id: Id;
  quote_number: string;
  customer_id: Id;
  status: QuotationStatus;
  valid_until: IsoDate | null;
  notes: string | null;
  total_amount: DecimalString;
  lines: SalesLine[];
  created_at: IsoDateTime;
  updated_at: IsoDateTime;
}

export interface QuotationInput {
  customer_id: Id;
  valid_until: IsoDate | null;
  notes: string | null;
  lines: SalesLineInput[];
}

export interface SalesOrder {
  id: Id;
  order_number: string;
  quotation_id: Id;
  customer_id: Id;
  status: SalesOrderStatus;
  total_amount: DecimalString;
  lines: SalesLine[];
  created_at: IsoDateTime;
  updated_at: IsoDateTime;
}

export interface InvoiceLine {
  line_number: number;
  product_id: Id;
  sku: string;
  product_name: string;
  description: string | null;
  quantity: DecimalString;
  unit_price: DecimalString;
  line_total: DecimalString;
}

export interface Invoice {
  id: Id;
  invoice_number: string;
  sales_order_id: Id;
  customer_id: Id;
  status: InvoiceStatus;
  invoice_date: IsoDate;
  due_date: IsoDate;
  total_amount: DecimalString;
  amount_paid: DecimalString;
  outstanding_amount: DecimalString;
  lines: InvoiceLine[];
  created_at: IsoDateTime;
  updated_at: IsoDateTime;
}

export interface InvoiceInput {
  invoice_date: IsoDate;
  due_date: IsoDate;
}

export interface Payment {
  id: Id;
  invoice_id: Id;
  amount: DecimalString;
  payment_date: IsoDate;
  reference: string | null;
  created_at: IsoDateTime;
}

export interface PaymentInput {
  amount: DecimalString;
  payment_date: IsoDate;
  reference: string | null;
}

/** The subset of a catalog product that Sales needs. */
export interface Product {
  id: Id;
  sku: string;
  name: string;
  is_active: boolean;
  tracks_inventory: boolean;
}
