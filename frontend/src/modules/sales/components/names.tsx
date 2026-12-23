"use client";

import Link from "next/link";

import { Skeleton } from "@/components/ui/skeleton";

import { useCustomer, useCustomerLookup, useProduct } from "../api";

/** Resolves a customer id to its name: from the cached first 100, else fetched on its own. */
export function useCustomerName(id: string | undefined): { name: string | undefined; isLoading: boolean } {
  const lookup = useCustomerLookup();
  const cached = lookup.data?.find((customer) => customer.id === id);
  const single = useCustomer(id, { enabled: !lookup.isPending && !cached });
  if (cached) return { name: cached.name, isLoading: false };
  if (single.data) return { name: single.data.name, isLoading: false };
  return { name: undefined, isLoading: lookup.isPending || single.isPending };
}

export function CustomerName({ id, link = false }: { id: string; link?: boolean }) {
  const { name, isLoading } = useCustomerName(id);
  if (isLoading) return <Skeleton className="inline-block h-4 w-28 align-middle" />;
  const label = name ?? "Unknown customer";
  if (!link) return <>{label}</>;
  return (
    <Link
      href={`/sales/customers/${id}`}
      onClick={(event) => event.stopPropagation()}
      className="font-medium text-primary underline-offset-4 hover:underline"
    >
      {label}
    </Link>
  );
}

export function ProductName({ id }: { id: string }) {
  const { data, isPending, isError } = useProduct(id);
  if (isPending) return <Skeleton className="inline-block h-4 w-32 align-middle" />;
  if (isError || !data) return <span className="text-muted-foreground">Unknown product</span>;
  return (
    <span>
      <span className="font-medium text-foreground">{data.name}</span>
      <span className="ml-1.5 text-xs text-muted-foreground">{data.sku}</span>
    </span>
  );
}
