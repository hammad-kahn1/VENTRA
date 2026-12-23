"use client";

import { useQuery } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowRight,
  Boxes,
  CircleDollarSign,
  ClipboardList,
  History,
  HandCoins,
  ListTodo,
  RotateCw,
  Wallet,
} from "lucide-react";
import Link from "next/link";
import { useMemo, useState } from "react";

import { AreaTrendChart } from "@/components/charts";
import { chartColors } from "@/components/charts/chart-primitives";
import { PageHeader } from "@/components/layout/page-header";
import { displayName, useAuth } from "@/components/shared/auth-provider";
import { DateRangeFilter, rangeForPreset, type DateRange } from "@/components/shared/date-range-filter";
import { StatCard, StatCardSkeleton } from "@/components/shared/stat-card";
import { StatusBadge } from "@/components/shared/status-badge";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { visibleNavSections } from "@/config/navigation";
import { apiFetch } from "@/lib/api/client";
import {
  keys,
  useCustomers,
  useInventoryReport,
  useInvoices,
  useReport,
  useSalesOrders,
  useUsers,
} from "@/lib/api/resources";
import type { AuditLogEntry, CompanyProfile, DashboardReport, MyTask, SalesReport } from "@/lib/api/types";
import { formatCompactCurrency, formatCurrency, formatDate, formatDateTime, formatQuantity, humanize, todayIso } from "@/lib/utils";
import { bucketize } from "@/modules/reports/buckets";

function greeting() {
  const hour = new Date().getHours();
  return hour < 12 ? "Good morning" : hour < 18 ? "Good afternoon" : "Good evening";
}

/** "sales_order.confirmed" → "Sales order confirmed" */
function describeAction(action: string) {
  const [entity, verb = ""] = action.split(".");
  return humanize(`${entity}_${verb}`);
}

function Panel({ title, icon: Icon, href, linkLabel, children }: { title: string; icon: typeof Boxes; href?: string; linkLabel?: string; children: React.ReactNode }) {
  return (
    <Card>
      <CardHeader className="flex flex-row items-center justify-between gap-3 space-y-0">
        <CardTitle className="flex items-center gap-2 text-base"><Icon className="size-4 text-muted-foreground" aria-hidden /> {title}</CardTitle>
        {href ? (
          <Button asChild variant="ghost" size="sm">
            <Link href={href}>{linkLabel ?? "View all"} <ArrowRight aria-hidden /></Link>
          </Button>
        ) : null}
      </CardHeader>
      <CardContent>{children}</CardContent>
    </Card>
  );
}

function Quiet({ children }: { children: React.ReactNode }) {
  return <p className="text-sm text-muted-foreground">{children}</p>;
}

export function DashboardView() {
  const { user, can } = useAuth();
  const [preset, setPreset] = useState("30");
  const [range, setRange] = useState<DateRange>(() => rangeForPreset("30"));

  const company = useQuery({
    queryKey: ["company-profile"],
    queryFn: () => apiFetch<CompanyProfile>("company-profile", { cache: "no-store" }),
  });
  const summary = useReport<DashboardReport>("dashboard", "reports:dashboard:read", range);
  const sales = useReport<SalesReport>("sales", "reports:sales:read", range);
  const inventory = useInventoryReport({ start_date: "", end_date: "" });
  const orders = useSalesOrders();
  const invoices = useInvoices();
  const customers = useCustomers();
  const users = useUsers();
  const myTasks = useQuery({
    queryKey: [...keys.projects, "my-tasks"],
    queryFn: () => apiFetch<MyTask[]>("projects/my-tasks", { cache: "no-store" }),
  });
  const activity = useQuery({
    queryKey: ["audit-logs", "recent"],
    queryFn: () => apiFetch<AuditLogEntry[]>("audit-logs", { cache: "no-store", query: { limit: 8 } }),
    enabled: can("audit_logs:read"),
  });

  const customerNames = useMemo(() => new Map((customers.data ?? []).map((row) => [row.id, row.name])), [customers.data]);
  const userNames = useMemo(() => new Map((users.data ?? []).map((row) => [row.id, row.full_name || row.email])), [users.data]);
  const trend = useMemo(
    () => bucketize(sales.data?.by_date ?? [], range, [{ key: "revenue", value: (row) => Number(row.fulfilled_order_revenue) }]),
    [sales.data, range],
  );
  const recentOrders = [...(orders.data ?? [])].sort((a, b) => b.created_at.localeCompare(a.created_at)).slice(0, 6);
  const today = todayIso();
  const overdue = (invoices.data ?? [])
    .filter((row) => (row.status === "issued" || row.status === "partially_paid") && row.due_date < today)
    .sort((a, b) => a.due_date.localeCompare(b.due_date))
    .slice(0, 6);
  const lowStock = (inventory.data?.stock_items ?? []).filter((row) => row.is_low_stock || Number(row.quantity) <= 0).slice(0, 6);
  const openTasks = (myTasks.data ?? []).filter((row) => row.status !== "done").slice(0, 6);
  const modules = visibleNavSections(can).flatMap((section) => section.items).filter((item) => item.href !== "/dashboard");
  const data = summary.data;
  const refreshing = summary.isRefetching || sales.isRefetching;

  return (
    <>
      <PageHeader
        title={`${greeting()}, ${user ? displayName(user) : "there"}`}
        description={company.data ? `Here is how ${company.data.company_name} is doing.` : "Here is how the business is doing."}
        breadcrumbs={[{ label: "Home", href: "/dashboard" }, { label: "Dashboard" }]}
        actions={
          <>
            {can("reports:dashboard:read") || can("reports:sales:read") ? (
              <DateRangeFilter preset={preset} range={range} onChange={(nextPreset, nextRange) => { setPreset(nextPreset); setRange(nextRange); }} />
            ) : null}
            <Button
              variant="outline"
              loading={refreshing}
              onClick={() => void Promise.all([summary.refetch(), sales.refetch(), inventory.refetch(), orders.refetch(), invoices.refetch(), myTasks.refetch(), activity.refetch()])}
            >
              {refreshing ? null : <RotateCw aria-hidden />} Refresh
            </Button>
          </>
        }
      />

      {summary.error ? (
        <Alert tone="danger" title="Key figures couldn’t be loaded" className="mb-6" action={<Button variant="outline" size="sm" onClick={() => void summary.refetch()}>Try again</Button>}>
          Other panels may still be up to date.
        </Alert>
      ) : null}

      {can("reports:dashboard:read") ? (
        <section aria-label="Key figures" className="mb-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {summary.isPending ? (
            Array.from({ length: 4 }, (_, index) => <StatCardSkeleton key={index} />)
          ) : data ? (
            <>
              <StatCard label="Sales revenue" value={formatCurrency(Number(data.sales_revenue))} icon={CircleDollarSign} hint={`${data.fulfilled_orders} orders fulfilled`} />
              <StatCard label="Receivables outstanding" value={formatCurrency(Number(data.receivables_outstanding))} icon={HandCoins} hint={`${formatCurrency(Number(data.receivables_overdue))} overdue`} />
              <StatCard label="Payables outstanding" value={formatCurrency(Number(data.payables_outstanding))} icon={Wallet} hint={`${formatCurrency(Number(data.payables_overdue))} overdue`} />
              <StatCard label="Low or out of stock" value={String(data.low_stock_products + data.out_of_stock_products)} icon={Boxes} hint={`of ${data.tracked_products} tracked products`} />
            </>
          ) : null}
        </section>
      ) : null}

      {modules.length === 0 ? (
        <Card className="mb-6 max-w-2xl">
          <CardHeader>
            <CardTitle>Welcome to VENTRA</CardTitle>
            <CardDescription>Your account does not have access to any business modules yet. Ask an administrator to assign you a role.</CardDescription>
          </CardHeader>
        </Card>
      ) : null}

      <div className="grid gap-6 xl:grid-cols-3">
        {can("reports:sales:read") ? (
          <AreaTrendChart
            title="Sales revenue"
            description="Revenue from fulfilled orders."
            data={trend}
            xKey="period"
            series={[{ key: "revenue", label: "Revenue", color: chartColors[0] }]}
            formatValue={(value) => formatCurrency(value)}
            formatAxis={(value) => formatCompactCurrency(value)}
            isLoading={sales.isPending}
            error={sales.error}
            onRetry={() => void sales.refetch()}
            className="xl:col-span-2"
          />
        ) : null}

        <Panel title="My open tasks" icon={ListTodo} href="/projects?tab=my-tasks">
          {myTasks.isPending ? <Quiet>Loading…</Quiet> : myTasks.error ? <Quiet>Your tasks couldn’t be loaded.</Quiet> : openTasks.length === 0 ? (
            <Quiet>No open tasks are assigned to you.</Quiet>
          ) : (
            <ul className="divide-y divide-border text-sm">
              {openTasks.map((task) => (
                <li key={task.id} className="flex items-center justify-between gap-3 py-2">
                  <span className="min-w-0">
                    <span className="block truncate font-medium">{task.title}</span>
                    <span className="text-xs text-muted-foreground">{task.project_code} · {task.due_date ? `due ${formatDate(task.due_date, "short")}` : "no due date"}</span>
                  </span>
                  <StatusBadge status={humanize(task.priority)} />
                </li>
              ))}
            </ul>
          )}
        </Panel>

        {can("sales_orders:read") ? (
          <Panel title="Recent sales orders" icon={ClipboardList} href="/sales/orders">
            {orders.isPending ? <Quiet>Loading…</Quiet> : recentOrders.length === 0 ? <Quiet>No sales orders yet.</Quiet> : (
              <ul className="divide-y divide-border text-sm">
                {recentOrders.map((order) => (
                  <li key={order.id} className="flex items-center justify-between gap-3 py-2">
                    <span className="min-w-0">
                      <span className="block truncate font-medium">{order.order_number}</span>
                      <span className="text-xs text-muted-foreground">{customerNames.get(order.customer_id) ?? "Customer"} · {formatDate(order.created_at, "short")}</span>
                    </span>
                    <span className="flex shrink-0 items-center gap-2">
                      <StatusBadge status={humanize(order.status)} />
                      <span className="tabular-nums">{formatCurrency(Number(order.total_amount))}</span>
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </Panel>
        ) : null}

        {can("invoices:read") ? (
          <Panel title="Overdue invoices" icon={AlertTriangle} href="/accounting">
            {invoices.isPending ? <Quiet>Loading…</Quiet> : overdue.length === 0 ? <Quiet>No invoices are overdue.</Quiet> : (
              <ul className="divide-y divide-border text-sm">
                {overdue.map((invoice) => (
                  <li key={invoice.id} className="flex items-center justify-between gap-3 py-2">
                    <span className="min-w-0">
                      <span className="block truncate font-medium">{invoice.invoice_number} · {customerNames.get(invoice.customer_id) ?? "Customer"}</span>
                      <span className="text-xs text-danger">Due {formatDate(invoice.due_date, "short")}</span>
                    </span>
                    <span className="tabular-nums font-medium">{formatCurrency(Number(invoice.outstanding_amount))}</span>
                  </li>
                ))}
              </ul>
            )}
          </Panel>
        ) : null}

        {can("reports:inventory:read") ? (
          <Panel title="Stock to reorder" icon={Boxes} href="/inventory">
            {inventory.isPending ? <Quiet>Loading…</Quiet> : inventory.error ? <Quiet>Stock levels couldn’t be loaded.</Quiet> : lowStock.length === 0 ? (
              <Quiet>Every tracked product is above its reorder level.</Quiet>
            ) : (
              <ul className="divide-y divide-border text-sm">
                {lowStock.map((item) => (
                  <li key={item.product_id} className="flex items-center justify-between gap-3 py-2">
                    <span className="min-w-0">
                      <span className="block truncate font-medium">{item.name}</span>
                      <span className="text-xs text-muted-foreground">{item.sku}{item.reorder_level !== null ? ` · reorder at ${formatQuantity(item.reorder_level)}` : ""}</span>
                    </span>
                    <span className="flex shrink-0 items-center gap-2">
                      <StatusBadge status={Number(item.quantity) <= 0 ? "Out of stock" : "Low stock"} />
                      <span className="tabular-nums">{formatQuantity(item.quantity)} {item.unit_code}</span>
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </Panel>
        ) : null}

        {can("audit_logs:read") ? (
          <Panel title="Recent activity" icon={History} href="/settings?tab=audit" linkLabel="Audit log">
            {activity.isPending ? <Quiet>Loading…</Quiet> : !activity.data?.length ? <Quiet>No activity recorded yet.</Quiet> : (
              <ul className="divide-y divide-border text-sm">
                {activity.data.map((entry) => (
                  <li key={entry.id} className="py-2">
                    <span className="block font-medium">{describeAction(entry.action)}</span>
                    <span className="text-xs text-muted-foreground">
                      {entry.actor_id ? userNames.get(entry.actor_id) ?? "A user" : "System"} · {formatDateTime(entry.occurred_at)}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </Panel>
        ) : null}

        {modules.length ? (
          <Panel title="Your modules" icon={ArrowRight}>
            <ul className="grid gap-2 text-sm sm:grid-cols-2 xl:grid-cols-1">
              {modules.slice(0, 8).map((item) => (
                <li key={item.href}>
                  <Link href={item.href} className="block rounded-lg border border-border px-3 py-2 transition-colors hover:bg-muted focus-visible:outline-2 focus-visible:outline-ring">
                    <span className="block font-medium">{item.title}</span>
                    {item.description ? <span className="block text-xs text-muted-foreground">{item.description}</span> : null}
                  </Link>
                </li>
              ))}
            </ul>
          </Panel>
        ) : null}
      </div>
    </>
  );
}
