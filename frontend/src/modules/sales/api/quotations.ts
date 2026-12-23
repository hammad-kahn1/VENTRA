"use client";

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiFetch, fetchPage } from "@/lib/api";

import type { Quotation, QuotationInput, QuotationStatus, SalesOrder } from "../types";
import { salesKeys, type ListParams } from "./keys";

export function useQuotationList(params: ListParams) {
  return useQuery({
    queryKey: salesKeys.quotationList(params),
    queryFn: () =>
      fetchPage<Quotation>("quotations", params, { status: params.status, customer_id: params.customerId }),
    placeholderData: keepPreviousData,
  });
}

export function useQuotation(id: string) {
  return useQuery({
    queryKey: salesKeys.quotation(id),
    queryFn: () => apiFetch<Quotation>(`quotations/${id}`),
    enabled: Boolean(id),
  });
}

export function useSaveQuotation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, values }: { id?: string; values: QuotationInput }) =>
      id
        ? apiFetch<Quotation>(`quotations/${id}`, { method: "PUT", body: values })
        : apiFetch<Quotation>("quotations", { method: "POST", body: values }),
    onSuccess: (quotation) => {
      queryClient.setQueryData(salesKeys.quotation(quotation.id), quotation);
      void queryClient.invalidateQueries({ queryKey: salesKeys.quotations() });
    },
  });
}

export function useChangeQuotationStatus(id: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (status: QuotationStatus) =>
      apiFetch<Quotation>(`quotations/${id}/status`, { method: "PATCH", body: { status } }),
    // Optimistic: show the new status straight away; roll back if the server refuses.
    onMutate: async (status) => {
      await queryClient.cancelQueries({ queryKey: salesKeys.quotation(id) });
      const previous = queryClient.getQueryData<Quotation>(salesKeys.quotation(id));
      if (previous) queryClient.setQueryData(salesKeys.quotation(id), { ...previous, status });
      return { previous };
    },
    onError: (_error, _status, context) => {
      if (context?.previous) queryClient.setQueryData(salesKeys.quotation(id), context.previous);
    },
    onSettled: () => queryClient.invalidateQueries({ queryKey: salesKeys.quotations() }),
  });
}

export function useConvertQuotation(id: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => apiFetch<SalesOrder>(`quotations/${id}/convert`, { method: "POST" }),
    onSuccess: (order) => {
      queryClient.setQueryData(salesKeys.order(order.id), order);
      void queryClient.invalidateQueries({ queryKey: salesKeys.quotations() });
      void queryClient.invalidateQueries({ queryKey: salesKeys.orders() });
    },
  });
}
