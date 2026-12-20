"use client";

import { useQuery } from "@tanstack/react-query";
import { Printer } from "lucide-react";

import { Button } from "@/components/ui/button";
import { apiFetch, toNumber } from "@/lib/api";
import { formatCurrency, formatDate, formatNumber } from "@/lib/utils";

import { useCustomer, useInvoice, useQuotation } from "../api";
import type { Customer } from "../types";
import type { DocumentLine } from "./document";
import { ProductName } from "./names";
import { invoiceStatusLabels, quotationStatusLabels } from "./status";

interface CompanyProfile {
  company_name: string;
  legal_name: string | null;
  tax_id: string | null;
  registration_number: string | null;
  email: string | null;
  phone: string | null;
  business_address: string | null;
}

function useCompanyProfile() {
  return useQuery({
    queryKey: ["company-profile"],
    queryFn: () => apiFetch<CompanyProfile>("company-profile"),
    staleTime: 10 * 60_000,
  });
}

interface PrintableProps {
  kind: "Quotation" | "Invoice";
  number: string;
  status: string;
  meta: { label: string; value: string }[];
  customer: Customer | undefined;
  lines: DocumentLine[];
  total: string;
  extraTotals?: { label: string; value: string }[];
  notes?: string | null;
}

/** A plain, print-ready document. The browser's "Save as PDF" turns it into a PDF. */
function Printable({ kind, number, status, meta, customer, lines, total, extraTotals = [], notes }: PrintableProps) {
  const company = useCompanyProfile();
  const profile = company.data;

  return (
    <main className="mx-auto max-w-3xl bg-white px-8 py-10 text-[13px] text-neutral-900 print:max-w-none print:p-0">
      <div className="mb-8 flex justify-end gap-2 print:hidden">
        <Button onClick={() => window.print()}>
          <Printer aria-hidden />
          Print or save as PDF
        </Button>
      </div>

      <header className="flex items-start justify-between gap-8 border-b border-neutral-300 pb-6">
        <div>
          <p className="text-lg font-semibold">{profile?.legal_name ?? profile?.company_name ?? "Your company"}</p>
          {profile?.business_address ? <p className="mt-1 whitespace-pre-line text-neutral-600">{profile.business_address}</p> : null}
          <p className="mt-1 text-neutral-600">{[profile?.email, profile?.phone].filter(Boolean).join(" · ")}</p>
          {profile?.tax_id ? <p className="text-neutral-600">Tax ID {profile.tax_id}</p> : null}
        </div>
        <div className="text-right">
          <h1 className="text-2xl font-semibold tracking-tight">{kind}</h1>
          <p className="mt-1 font-medium">{number}</p>
          <p className="text-neutral-600">{status}</p>
        </div>
      </header>

      <section className="mt-6 grid grid-cols-2 gap-8">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wide text-neutral-500">{kind === "Invoice" ? "Bill to" : "Prepared for"}</p>
          <p className="mt-1 font-medium">{customer?.name ?? "—"}</p>
          {customer?.billing_address ? <p className="whitespace-pre-line text-neutral-600">{customer.billing_address}</p> : null}
          {customer?.tax_id ? <p className="text-neutral-600">Tax ID {customer.tax_id}</p> : null}
        </div>
        <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 self-start text-right">
          {meta.map((item) => (
            <div key={item.label} className="contents">
              <dt className="text-neutral-500">{item.label}</dt>
              <dd>{item.value}</dd>
            </div>
          ))}
        </dl>
      </section>

      <table className="mt-8 w-full border-collapse">
        <thead>
          <tr className="border-b border-neutral-300 text-left text-xs uppercase tracking-wide text-neutral-500">
            <th className="py-2 pr-2 font-semibold">#</th>
            <th className="py-2 pr-2 font-semibold">Product</th>
            <th className="py-2 pr-2 text-right font-semibold">Qty</th>
            <th className="py-2 pr-2 text-right font-semibold">Unit price</th>
            <th className="py-2 text-right font-semibold">Amount</th>
          </tr>
        </thead>
        <tbody>
          {lines.map((line) => (
            <tr key={line.line_number} className="border-b border-neutral-200 align-top">
              <td className="py-2 pr-2 text-neutral-500">{line.line_number}</td>
              <td className="py-2 pr-2">{line.product_name ? `${line.product_name} (${line.sku})` : <ProductName id={line.product_id} />}</td>
              <td className="py-2 pr-2 text-right tabular-nums">{formatNumber(toNumber(line.quantity))}</td>
              <td className="py-2 pr-2 text-right tabular-nums">{formatCurrency(toNumber(line.unit_price))}</td>
              <td className="py-2 text-right tabular-nums">{formatCurrency(toNumber(line.line_total))}</td>
            </tr>
          ))}
        </tbody>
      </table>

      <dl className="ml-auto mt-4 w-64 space-y-1">
        <div className="flex justify-between border-t border-neutral-300 pt-2 text-base font-semibold">
          <dt>Total</dt>
          <dd className="tabular-nums">{formatCurrency(toNumber(total))}</dd>
        </div>
        {extraTotals.map((item) => (
          <div key={item.label} className="flex justify-between">
            <dt className="text-neutral-600">{item.label}</dt>
            <dd className="tabular-nums">{item.value}</dd>
          </div>
        ))}
      </dl>

      {notes ? (
        <section className="mt-8">
          <p className="text-xs font-semibold uppercase tracking-wide text-neutral-500">Notes</p>
          <p className="mt-1 whitespace-pre-line">{notes}</p>
        </section>
      ) : null}
    </main>
  );
}

function PrintState({ text }: { text: string }) {
  return <main className="grid min-h-dvh place-items-center p-6 text-sm text-neutral-600">{text}</main>;
}

export function QuotationPrint({ id }: { id: string }) {
  const quotation = useQuotation(id);
  const customer = useCustomer(quotation.data?.customer_id);
  if (quotation.isPending) return <PrintState text="Preparing the quotation…" />;
  if (quotation.isError) return <PrintState text="This quotation couldn't be loaded. Close this tab and try again." />;
  const q = quotation.data;
  return (
    <Printable
      kind="Quotation"
      number={q.quote_number}
      status={quotationStatusLabels[q.status]}
      meta={[
        { label: "Date", value: formatDate(q.created_at) },
        { label: "Valid until", value: q.valid_until ? formatDate(q.valid_until) : "No expiry" },
      ]}
      customer={customer.data}
      lines={q.lines}
      total={q.total_amount}
      notes={q.notes}
    />
  );
}

export function InvoicePrint({ id }: { id: string }) {
  const invoice = useInvoice(id);
  const customer = useCustomer(invoice.data?.customer_id);
  if (invoice.isPending) return <PrintState text="Preparing the invoice…" />;
  if (invoice.isError) return <PrintState text="This invoice couldn't be loaded. Close this tab and try again." />;
  const inv = invoice.data;
  return (
    <Printable
      kind="Invoice"
      number={inv.invoice_number}
      status={invoiceStatusLabels[inv.status]}
      meta={[
        { label: "Invoice date", value: formatDate(inv.invoice_date) },
        { label: "Due date", value: formatDate(inv.due_date) },
      ]}
      customer={customer.data}
      lines={inv.lines}
      total={inv.total_amount}
      extraTotals={[
        { label: "Paid", value: formatCurrency(toNumber(inv.amount_paid)) },
        { label: "Balance due", value: formatCurrency(toNumber(inv.outstanding_amount)) },
      ]}
    />
  );
}
