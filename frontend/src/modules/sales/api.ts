import { useQuery } from "@tanstack/react-query";

import { apiFetch } from "@/lib/api/client";

import type { Customer, Product, Quotation, SalesOrder } from "./types";

const PAGE_SIZE = 100;

async function fetchAll<T>(path: string, params: Record<string, string | number | boolean> = {}): Promise<T[]> {
  const records: T[] = [];
  for (let offset = 0; ; offset += PAGE_SIZE) {
    const page = await apiFetch<T[]>(path, {
      cache: "no-store",
      query: { ...params, limit: PAGE_SIZE, offset },
    });
    records.push(...page);
    if (page.length < PAGE_SIZE) return records;
  }
}

export const salesKeys = {
  customers: ["sales", "customers"] as const,
  products: ["sales", "products"] as const,
  quotations: ["sales", "quotations"] as const,
  orders: ["sales", "orders"] as const,
};

export function useSalesCustomers() {
  return useQuery({ queryKey: salesKeys.customers, queryFn: () => fetchAll<Customer>("customers") });
}

export function useSalesProducts() {
  return useQuery({ queryKey: salesKeys.products, queryFn: () => fetchAll<Product>("products") });
}

export function useQuotations() {
  return useQuery({ queryKey: salesKeys.quotations, queryFn: () => fetchAll<Quotation>("quotations") });
}

export function useSalesOrders() {
  return useQuery({ queryKey: salesKeys.orders, queryFn: () => fetchAll<SalesOrder>("sales-orders") });
}

