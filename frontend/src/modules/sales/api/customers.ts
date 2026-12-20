"use client";

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiFetch, fetchFirst100, fetchPage } from "@/lib/api";

import type { Customer, CustomerFields } from "../types";
import { salesKeys, type ListParams } from "./keys";

export function useCustomerList(params: ListParams) {
  return useQuery({
    queryKey: salesKeys.customerList(params),
    queryFn: () =>
      fetchPage<Customer>("customers", params, {
        q: params.search?.trim() || undefined,
        is_active: params.isActive,
      }),
    placeholderData: keepPreviousData,
  });
}

/** First 100 customers by name, for pickers and for showing names in other lists. */
export function useCustomerLookup() {
  return useQuery({
    queryKey: salesKeys.customerLookup(),
    queryFn: () => fetchFirst100<Customer>("customers"),
    staleTime: 5 * 60_000,
  });
}

export function useCustomer(id: string | undefined, options: { enabled?: boolean } = {}) {
  return useQuery({
    queryKey: salesKeys.customer(id ?? ""),
    queryFn: () => apiFetch<Customer>(`customers/${id}`),
    enabled: Boolean(id) && (options.enabled ?? true),
  });
}

export function useSaveCustomer() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, values }: { id?: string; values: CustomerFields }) =>
      id
        ? apiFetch<Customer>(`customers/${id}`, { method: "PUT", body: values })
        : apiFetch<Customer>("customers", { method: "POST", body: values }),
    onSuccess: (customer) => {
      queryClient.setQueryData(salesKeys.customer(customer.id), customer);
      void queryClient.invalidateQueries({ queryKey: salesKeys.customers() });
    },
  });
}

export function useDeactivateCustomer() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => apiFetch<Customer>(`customers/${id}/deactivate`, { method: "PATCH" }),
    // Optimistic: the badge flips immediately and rolls back if the server refuses.
    onMutate: async (id) => {
      await queryClient.cancelQueries({ queryKey: salesKeys.customer(id) });
      const previous = queryClient.getQueryData<Customer>(salesKeys.customer(id));
      if (previous) queryClient.setQueryData(salesKeys.customer(id), { ...previous, is_active: false });
      return { previous };
    },
    onError: (_error, id, context) => {
      if (context?.previous) queryClient.setQueryData(salesKeys.customer(id), context.previous);
    },
    onSettled: () => queryClient.invalidateQueries({ queryKey: salesKeys.customers() }),
  });
}
