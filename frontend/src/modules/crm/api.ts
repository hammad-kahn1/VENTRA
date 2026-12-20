"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { delay, mockResponse } from "@/lib/api";

import { demoCustomers } from "./data";
import type { CustomerFormValues } from "./schema";
import type { Customer } from "./types";

// Demo layer: these hooks are replaced by apiFetch("/customers") calls when CRM is connected.

export const customerKeys = {
  all: ["customers"] as const,
  list: () => [...customerKeys.all, "list"] as const,
};

export function useCustomers() {
  return useQuery<Customer[]>({
    queryKey: customerKeys.list(),
    queryFn: () => mockResponse(demoCustomers, []),
  });
}

export function useCreateCustomer() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (values: CustomerFormValues): Promise<Customer> => {
      await delay(800);
      return {
        ...values,
        phone: values.phone ?? "",
        city: values.city ?? "",
        id: `c-${values.email}`,
        balance: 0,
        status: "Active",
        since: new Date().toISOString().slice(0, 10),
      };
    },
    onSuccess: (customer) => {
      queryClient.setQueryData<Customer[]>(customerKeys.list(), (current = []) => [customer, ...current]);
    },
  });
}

export function useDeleteCustomer() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) => {
      await delay(700);
      return id;
    },
    onSuccess: (id) => {
      queryClient.setQueryData<Customer[]>(customerKeys.list(), (current = []) =>
        current.filter((customer) => customer.id !== id),
      );
    },
  });
}
