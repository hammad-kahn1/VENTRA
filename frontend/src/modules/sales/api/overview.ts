"use client";

import { useQuery } from "@tanstack/react-query";

import { fetchFirst100, toNumber } from "@/lib/api";

import type { Invoice, Quotation, SalesOrder } from "../types";
import { salesKeys } from "./keys";

export interface Count {
  value: number;
  /** True when the API returned its maximum of 100 rows, so the real number may be higher. */
  atLeast: boolean;
}

const count = (rows: unknown[]): Count => ({ value: rows.length, atLeast: rows.length === 100 });

/**
 * Work waiting in each stage of the sales flow, counted from the list endpoints.
 * TODO(step 7): switch to GET /reports/sales once Reports is built.
 */
export function useSalesOverview() {
  return useQuery({
    queryKey: [...salesKeys.all, "overview"],
    queryFn: async () => {
      const [sent, pending, confirmed, issued, partlyPaid] = await Promise.all([
        fetchFirst100<Quotation>("quotations", { status: "sent" }),
        fetchFirst100<SalesOrder>("sales-orders", { status: "pending" }),
        fetchFirst100<SalesOrder>("sales-orders", { status: "confirmed" }),
        fetchFirst100<Invoice>("invoices", { status: "issued" }),
        fetchFirst100<Invoice>("invoices", { status: "partially_paid" }),
      ]);
      const open = [...issued, ...partlyPaid];
      return {
        awaitingReply: count(sent),
        toConfirm: count(pending),
        toFulfil: count(confirmed),
        unpaid: { ...count(open), atLeast: issued.length === 100 || partlyPaid.length === 100 },
        owed: open.reduce((sum, invoice) => sum + toNumber(invoice.outstanding_amount), 0),
        open,
      };
    },
  });
}
