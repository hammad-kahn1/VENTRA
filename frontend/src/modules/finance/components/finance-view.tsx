"use client";

import { AlertTriangle, CalendarClock, Download, HandCoins, Wallet } from "lucide-react";
import Link from "next/link";
import { useMemo, useState } from "react";

import { BarComparisonChart } from "@/components/charts";
import { chartColors } from "@/components/charts/chart-primitives";
import { PageHeader } from "@/components/layout/page-header";
import { useAuth } from "@/components/shared/auth-provider";
import { EmptyState } from "@/components/shared/empty-state";
import { RequirePermission } from "@/components/shared/require-permission";
import { StatCard, StatCardSkeleton } from "@/components/shared/stat-card";
import { StatusBadge } from "@/components/shared/status-badge";
import { DataTable } from "@/components/tables/data-table";
import { dataTableColumnHelper } from "@/components/tables/table-features";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useCustomers, useInvoices, usePayments, useReport, useSupplierBills, useSupplierPayments, useSuppliers } from "@/lib/api/resources";
import type { BalanceReport, DocumentStatus } from "@/lib/api/types";
import { addDaysIso, daysBetween, downloadCsv, formatCompactCurrency, formatCurrency, formatDate, todayIso } from "@/lib/utils";

const OPEN: DocumentStatus[] = ["issued", "partially_paid"];
const BUCKETS = ["current", "d1_30", "d31_60", "d61_90", "d90_plus"] as const;
type Bucket = (typeof BUCKETS)[number];
const BUCKET_LABELS: Record<Bucket, string> = {
  current: "Not yet due",
  d1_30: "1–30 days",
  d31_60: "31–60 days",
  d61_90: "61–90 days",
  d90_plus: "Over 90 days",
};

type AgingRow = { id: string; party: string; total: number; documents: number } & Record<Bucket, number>;
type OpenDocument = { id: string; number: string; party: string; status: DocumentStatus; due_date: string; outstanding: string };

function bucketFor(dueDate: string, today: string): Bucket {
  const late = daysBetween(dueDate, today);
  if (late <= 0) return "current";
  if (late <= 30) return "d1_30";
  if (late <= 60) return "d31_60";
  if (late <= 90) return "d61_90";
  return "d90_plus";
}

function cents(value: number) {
  return Math.round(value * 100) / 100;
}

/** Groups open documents by counterparty and days past due. */
function age(documents: { party_id: string; party: string; due_date: string; outstanding: string }[]): AgingRow[] {
  const today = todayIso();
  const rows = new Map<string, AgingRow>();
  for (const doc of documents) {
    const row = rows.get(doc.party_id) ?? {
      id: doc.party_id,
      party: doc.party,
      total: 0,
      documents: 0,
      current: 0,
      d1_30: 0,
      d31_60: 0,
      d61_90: 0,
      d90_plus: 0,
    };
    const amount = Number(doc.outstanding);
    const bucket = bucketFor(doc.due_date, today);
    row[bucket] = cents(row[bucket] + amount);
    row.total = cents(row.total + amount);
    row.documents += 1;
    rows.set(doc.party_id, row);
  }
  return [...rows.values()];
}

const agingHelper = dataTableColumnHelper<AgingRow>();
const agingColumns = (partyLabel: string) =>
  agingHelper.columns([
    agingHelper.accessor("party", { header: partyLabel, cell: (info) => <span className="font-medium text-foreground">{info.getValue()}</span> }),
    agingHelper.accessor("documents", { header: "Open", meta: { align: "right" } }),
    ...BUCKETS.map((bucket) =>
      agingHelper.accessor(bucket, {
        header: BUCKET_LABELS[bucket],
        cell: (info) => (info.getValue() ? formatCurrency(info.getValue()) : "—"),
        meta: { align: "right" },
      }),
    ),
    agingHelper.accessor("total", { header: "Total", cell: (info) => <span className="font-semibold">{formatCurrency(info.getValue())}</span>, meta: { align: "right" } }),
  ]);
const receivableColumns = agingColumns("Customer");
const payableColumns = agingColumns("Supplier");

function exportAging(name: string, partyLabel: string, rows: AgingRow[]) {
  downloadCsv(name, [
    { header: partyLabel, value: (row: AgingRow) => row.party },
    { header: "Open documents", value: (row) => row.documents },
    ...BUCKETS.map((bucket) => ({ header: BUCKET_LABELS[bucket], value: (row: AgingRow) => row[bucket].toFixed(2) })),
    { header: "Total", value: (row) => row.total.toFixed(2) },
  ], rows);
}

function AgingSummary({ rows }: { rows: AgingRow[] }) {
  const totals = BUCKETS.map((bucket) => ({ bucket, amount: cents(rows.reduce((sum, row) => sum + row[bucket], 0)) }));
  const grand = cents(totals.reduce((sum, item) => sum + item.amount, 0));
  return (
    <dl className="mb-4 grid grid-cols-2 gap-3 sm:grid-cols-5">
      {totals.map(({ bucket, amount }) => (
        <div key={bucket} className="rounded-lg border border-border bg-card px-3 py-2">
          <dt className="text-xs text-muted-foreground">{BUCKET_LABELS[bucket]}</dt>
          <dd className="font-semibold tabular-nums">{formatCurrency(amount)}</dd>
          <dd className="mt-1 h-1.5 overflow-hidden rounded-full bg-muted" aria-hidden>
            <span className="block h-full rounded-full bg-primary" style={{ width: `${grand ? (amount / grand) * 100 : 0}%` }} />
          </dd>
        </div>
      ))}
    </dl>
  );
}

const ALL_TIME = { start_date: "", end_date: "" };

type FinanceTab = "receivables" | "payables";

export function FinanceView() {
  const { can } = useAuth();
  const [tab, setTab] = useState<FinanceTab>(can("invoices:read") ? "receivables" : "payables");
  const receivablesReport = useReport<BalanceReport>("accounts-receivable", "reports:receivables:read", ALL_TIME);
  const payablesReport = useReport<BalanceReport>("accounts-payable", "reports:payables:read", ALL_TIME);
  const invoices = useInvoices();
  const bills = useSupplierBills();
  const payments = usePayments();
  const supplierPayments = useSupplierPayments();
  const customers = useCustomers();
  const suppliers = useSuppliers();

  const customerNames = useMemo(() => new Map((customers.data ?? []).map((row) => [row.id, row.name])), [customers.data]);
  const supplierNames = useMemo(() => new Map((suppliers.data ?? []).map((row) => [row.id, row.name])), [suppliers.data]);

  const openInvoices = useMemo<OpenDocument[]>(
    () =>
      (invoices.data ?? [])
        .filter((row) => OPEN.includes(row.status))
        .map((row) => ({ id: row.customer_id, number: row.invoice_number, party: customerNames.get(row.customer_id) ?? "Customer", status: row.status, due_date: row.due_date, outstanding: row.outstanding_amount })),
    [invoices.data, customerNames],
  );
  const openBills = useMemo<OpenDocument[]>(
    () =>
      (bills.data ?? [])
        .filter((row) => OPEN.includes(row.status))
        .map((row) => ({ id: row.supplier_id, number: row.bill_number, party: supplierNames.get(row.supplier_id) ?? "Supplier", status: row.status, due_date: row.due_date, outstanding: row.outstanding_amount })),
    [bills.data, supplierNames],
  );
  const receivableAging = useMemo(() => age(openInvoices.map((row) => ({ ...row, party_id: row.id }))), [openInvoices]);
  const payableAging = useMemo(() => age(openBills.map((row) => ({ ...row, party_id: row.id }))), [openBills]);

  const cashFlow = useMemo(() => {
    if (!payments.data && !supplierPayments.data) return undefined;
    const months: { key: string; period: string; received: number; paid: number }[] = [];
    const today = todayIso();
    for (let index = 11; index >= 0; index -= 1) {
      const date = new Date(`${today.slice(0, 7)}-01T00:00:00Z`);
      date.setUTCMonth(date.getUTCMonth() - index);
      months.push({
        key: date.toISOString().slice(0, 7),
        period: new Intl.DateTimeFormat(undefined, { month: "short", year: "2-digit", timeZone: "UTC" }).format(date),
        received: 0,
        paid: 0,
      });
    }
    const byKey = new Map(months.map((row) => [row.key, row]));
    for (const row of payments.data ?? []) {
      const month = byKey.get(row.payment_date.slice(0, 7));
      if (month) month.received = cents(month.received + Number(row.amount));
    }
    for (const row of supplierPayments.data ?? []) {
      const month = byKey.get(row.payment_date.slice(0, 7));
      if (month) month.paid = cents(month.paid + Number(row.amount));
    }
    return months;
  }, [payments.data, supplierPayments.data]);

  const horizon = addDaysIso(todayIso(), 14);
  const upcoming = [
    ...openInvoices.map((row) => ({ ...row, kind: "Receivable" as const })),
    ...openBills.map((row) => ({ ...row, kind: "Payable" as const })),
  ]
    .filter((row) => row.due_date <= horizon)
    .sort((a, b) => a.due_date.localeCompare(b.due_date))
    .slice(0, 12);

  const headline = (report: BalanceReport | undefined, loading: boolean, label: string, icon: typeof HandCoins) =>
    loading ? (
      <>
        <StatCardSkeleton />
        <StatCardSkeleton />
      </>
    ) : (
      <>
        <StatCard label={`${label} outstanding`} value={formatCurrency(Number(report?.outstanding ?? 0))} icon={icon} />
        <StatCard label={`${label} overdue`} value={formatCurrency(Number(report?.overdue ?? 0))} icon={AlertTriangle} />
      </>
    );

  return (
    <>
      <PageHeader
        title="Finance"
        description="Where money stands today: what customers owe, what is owed to suppliers, and cash movement."
        breadcrumbs={[{ label: "Home", href: "/dashboard" }, { label: "Finance" }]}
        actions={can("invoices:read", "supplier_bills:read") ? <Button asChild variant="outline"><Link href="/accounting">Open accounting</Link></Button> : null}
      />
      <RequirePermission any={["payments:read", "supplier_payments:read", "reports:receivables:read", "reports:payables:read", "invoices:read", "supplier_bills:read"]}>
        <div className="mb-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {can("reports:receivables:read") ? headline(receivablesReport.data, receivablesReport.isPending, "Receivables", HandCoins) : null}
          {can("reports:payables:read") ? headline(payablesReport.data, payablesReport.isPending, "Payables", Wallet) : null}
        </div>

        <div className="mb-6 grid gap-6 xl:grid-cols-3">
          {can("payments:read") || can("supplier_payments:read") ? (
            <BarComparisonChart
              title="Cash in and out"
              description="Payments received from customers and paid to suppliers, last 12 months."
              data={cashFlow}
              xKey="period"
              xLabel="Month"
              series={[
                ...(can("payments:read") ? [{ key: "received", label: "Received", color: chartColors[0] }] : []),
                ...(can("supplier_payments:read") ? [{ key: "paid", label: "Paid out", color: chartColors[2] }] : []),
              ]}
              formatValue={(value) => formatCurrency(value)}
              formatAxis={(value) => formatCompactCurrency(value)}
              isLoading={payments.isLoading || supplierPayments.isLoading}
              error={payments.error ?? supplierPayments.error}
              className="xl:col-span-2"
            />
          ) : null}
          {can("invoices:read") || can("supplier_bills:read") ? (
            <section className="rounded-xl border border-border bg-card p-5">
              <h2 className="mb-1 flex items-center gap-2 text-base font-semibold"><CalendarClock className="size-4 text-muted-foreground" aria-hidden /> Due within 14 days</h2>
              <p className="mb-4 text-sm text-muted-foreground">Including anything already overdue.</p>
              {invoices.isLoading || bills.isLoading ? (
                <p className="text-sm text-muted-foreground">Loading…</p>
              ) : upcoming.length === 0 ? (
                <p className="text-sm text-muted-foreground">Nothing falls due in the next two weeks.</p>
              ) : (
                <ul className="divide-y divide-border text-sm">
                  {upcoming.map((row) => (
                    <li key={`${row.kind}-${row.number}`} className="flex items-center justify-between gap-3 py-2">
                      <span className="min-w-0">
                        <span className="block truncate font-medium">{row.number} · {row.party}</span>
                        <span className="text-xs text-muted-foreground">{row.kind} · due {formatDate(row.due_date, "short")}</span>
                      </span>
                      <span className="flex shrink-0 items-center gap-2">
                        {row.due_date < todayIso() ? <StatusBadge status="Overdue" /> : null}
                        <span className="tabular-nums font-medium">{formatCurrency(Number(row.outstanding))}</span>
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          ) : null}
        </div>

        {can("invoices:read") || can("supplier_bills:read") ? (
          <Tabs value={tab} onValueChange={(value) => setTab(value as FinanceTab)}>
            <TabsList aria-label="Aging">
              {can("invoices:read") ? <TabsTrigger value="receivables">Receivables aging</TabsTrigger> : null}
              {can("supplier_bills:read") ? <TabsTrigger value="payables">Payables aging</TabsTrigger> : null}
            </TabsList>
            <TabsContent value="receivables">
              <AgingSummary rows={receivableAging} />
              <DataTable
                label="Receivables by customer"
                columns={receivableColumns}
                data={receivableAging}
                isLoading={invoices.isPending}
                error={invoices.error}
                onRetry={() => void invoices.refetch()}
                searchPlaceholder="Search customers…"
                initialSorting={[{ id: "total", desc: true }]}
                toolbarActions={
                  <Button variant="outline" size="sm" disabled={!receivableAging.length} onClick={() => exportAging("receivables-aging", "Customer", receivableAging)}>
                    <Download aria-hidden /> Export
                  </Button>
                }
                emptyState={<EmptyState icon={HandCoins} title="No open receivables" description="Every issued invoice is paid." />}
              />
            </TabsContent>
            <TabsContent value="payables">
              <AgingSummary rows={payableAging} />
              <DataTable
                label="Payables by supplier"
                columns={payableColumns}
                data={payableAging}
                isLoading={bills.isPending}
                error={bills.error}
                onRetry={() => void bills.refetch()}
                searchPlaceholder="Search suppliers…"
                initialSorting={[{ id: "total", desc: true }]}
                toolbarActions={
                  <Button variant="outline" size="sm" disabled={!payableAging.length} onClick={() => exportAging("payables-aging", "Supplier", payableAging)}>
                    <Download aria-hidden /> Export
                  </Button>
                }
                emptyState={<EmptyState icon={Wallet} title="No open payables" description="Every issued supplier bill is paid." />}
              />
            </TabsContent>
          </Tabs>
        ) : null}
      </RequirePermission>
    </>
  );
}
