"use client";

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiFetch, fetchFirst100, fetchPage } from "@/lib/api";

import type { Invoice, InvoiceInput, Payment, PaymentInput } from "../types";
import { salesKeys, type ListParams } from "./keys";

export function useInvoiceList(params: ListParams) {
  return useQuery({
    queryKey: salesKeys.invoiceList(params),
    queryFn: () =>
      fetchPage<Invoice>("invoices", params, { status: params.status, customer_id: params.customerId }),
    placeholderData: keepPreviousData,
  });
}

/** A customer's 100 most recent invoices, used for their outstanding balance. */
export function useCustomerInvoices(customerId: string) {
  return useQuery({
    queryKey: salesKeys.invoiceList({ pageIndex: 0, pageSize: 100, customerId }),
    queryFn: () => fetchFirst100<Invoice>("invoices", { customer_id: customerId }),
  });
}

export function useInvoice(id: string) {
  return useQuery({
    queryKey: salesKeys.invoice(id),
    queryFn: () => apiFetch<Invoice>(`invoices/${id}`),
    enabled: Boolean(id),
  });
}

/**
 * Finds the invoice for a sales order. The API has no `sales_order_id` filter, so this
 * looks through the customer's 100 most recent invoices.
 */
export function useInvoiceForOrder(orderId: string, customerId: string | undefined, enabled: boolean) {
  return useQuery({
    queryKey: [...salesKeys.invoices(), "for-order", orderId],
    queryFn: async () => {
      const invoices = await fetchFirst100<Invoice>("invoices", { customer_id: customerId });
      return invoices.find((invoice) => invoice.sales_order_id === orderId && invoice.status !== "cancelled") ?? null;
    },
    enabled: enabled && Boolean(customerId),
  });
}

export function useInvoicePayments(invoiceId: string) {
  return useQuery({
    queryKey: salesKeys.invoicePayments(invoiceId),
    queryFn: () => apiFetch<Payment[]>(`invoices/${invoiceId}/payments`),
  });
}

export function useCreateInvoice(orderId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (values: InvoiceInput) =>
      apiFetch<Invoice>(`invoices/from-sales-order/${orderId}`, { method: "POST", body: values }),
    onSuccess: (invoice) => {
      queryClient.setQueryData(salesKeys.invoice(invoice.id), invoice);
      void queryClient.invalidateQueries({ queryKey: salesKeys.invoices() });
    },
  });
}

export function useInvoiceAction(id: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (action: "issue" | "cancel") => apiFetch<Invoice>(`invoices/${id}/${action}`, { method: "POST" }),
    onSuccess: (invoice) => {
      queryClient.setQueryData(salesKeys.invoice(invoice.id), invoice);
      void queryClient.invalidateQueries({ queryKey: salesKeys.invoices() });
    },
  });
}

/**
 * Records a payment. The key is created once per dialog opening and reused on retries,
 * so a retried request after a network drop can't record the payment twice.
 */
export function useRecordPayment(invoiceId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ values, idempotencyKey }: { values: PaymentInput; idempotencyKey: string }) =>
      apiFetch<Payment>(`invoices/${invoiceId}/payments`, {
        method: "POST",
        body: values,
        headers: { "Idempotency-Key": idempotencyKey },
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: salesKeys.invoices() });
    },
  });
}

