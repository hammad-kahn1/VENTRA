"use client";

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiFetch, fetchFirst100, fetchPage } from "@/lib/api";

import type { SalesOrder } from "../types";
import { salesKeys, type ListParams } from "./keys";

export function useOrderList(params: ListParams) {
  return useQuery({
    queryKey: salesKeys.orderList(params),
    queryFn: () =>
      fetchPage<SalesOrder>("sales-orders", params, { status: params.status, customer_id: params.customerId }),
    placeholderData: keepPreviousData,
  });
}

export function useOrder(id: string) {
  return useQuery({
    queryKey: salesKeys.order(id),
    queryFn: () => apiFetch<SalesOrder>(`sales-orders/${id}`),
    enabled: Boolean(id),
  });
}

/**
 * Finds the order created from a quotation. The API has no `quotation_id` filter, so this
 * looks through the customer's 100 most recent orders.
 */
export function useOrderForQuotation(quotationId: string, customerId: string | undefined, enabled: boolean) {
  return useQuery({
    queryKey: [...salesKeys.orders(), "for-quotation", quotationId],
    queryFn: async () => {
      const orders = await fetchFirst100<SalesOrder>("sales-orders", { customer_id: customerId });
      return orders.find((order) => order.quotation_id === quotationId) ?? null;
    },
    enabled: enabled && Boolean(customerId),
  });
}

type OrderAction = "confirm" | "fulfil" | "cancel";

/** Confirm (pending → confirmed), fulfil (takes stock out) or cancel (reverses stock if fulfilled). */
export function useOrderAction(id: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (action: OrderAction) =>
      action === "confirm"
        ? apiFetch<SalesOrder>(`sales-orders/${id}/status`, { method: "PATCH", body: { status: "confirmed" } })
        : apiFetch<SalesOrder>(`sales-orders/${id}/${action}`, { method: "POST" }),
    onSuccess: (order) => {
      queryClient.setQueryData(salesKeys.order(order.id), order);
      void queryClient.invalidateQueries({ queryKey: salesKeys.orders() });
      // Fulfilling and cancelling change stock, which other modules read.
      void queryClient.invalidateQueries({ queryKey: ["inventory"] });
    },
  });
}
