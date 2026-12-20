import type { PageRequest } from "@/lib/api";

export interface ListParams extends PageRequest {
  search?: string;
  status?: string;
  customerId?: string;
  isActive?: boolean;
}

/** Query keys. Invalidating a prefix such as `salesKeys.quotations()` refreshes every list and detail below it. */
export const salesKeys = {
  all: ["sales"] as const,
  customers: () => [...salesKeys.all, "customers"] as const,
  customerList: (params: ListParams) => [...salesKeys.customers(), "list", params] as const,
  customerLookup: () => [...salesKeys.customers(), "lookup"] as const,
  customer: (id: string) => [...salesKeys.customers(), "detail", id] as const,
  quotations: () => [...salesKeys.all, "quotations"] as const,
  quotationList: (params: ListParams) => [...salesKeys.quotations(), "list", params] as const,
  quotation: (id: string) => [...salesKeys.quotations(), "detail", id] as const,
  orders: () => [...salesKeys.all, "orders"] as const,
  orderList: (params: ListParams) => [...salesKeys.orders(), "list", params] as const,
  order: (id: string) => [...salesKeys.orders(), "detail", id] as const,
  invoices: () => [...salesKeys.all, "invoices"] as const,
  invoiceList: (params: ListParams) => [...salesKeys.invoices(), "list", params] as const,
  invoice: (id: string) => [...salesKeys.invoices(), "detail", id] as const,
  invoicePayments: (id: string) => [...salesKeys.invoices(), "payments", id] as const,
  products: () => [...salesKeys.all, "products"] as const,
  productSearch: (search: string) => [...salesKeys.products(), "search", search] as const,
  product: (id: string) => [...salesKeys.products(), "detail", id] as const,
};
