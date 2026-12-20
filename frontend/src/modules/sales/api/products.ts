"use client";

import { useQuery } from "@tanstack/react-query";

import { apiFetch } from "@/lib/api";

import type { Product } from "../types";
import { salesKeys } from "./keys";

/** Active products matching `search` (by SKU or name), for the line-item picker. */
export function useProductSearch(search: string) {
  const q = search.trim();
  return useQuery({
    queryKey: salesKeys.productSearch(q),
    queryFn: () =>
      apiFetch<Product[]>("products", { query: { is_active: true, q: q || undefined, limit: 20 } }),
    staleTime: 5 * 60_000,
  });
}

export function useProduct(id: string | undefined) {
  return useQuery({
    queryKey: salesKeys.product(id ?? ""),
    queryFn: () => apiFetch<Product>(`products/${id}`),
    enabled: Boolean(id),
    staleTime: 5 * 60_000,
  });
}
