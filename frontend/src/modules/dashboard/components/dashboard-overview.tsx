"use client";

import { Boxes, CircleDollarSign, ClipboardList, Plus, ReceiptText, RotateCw } from "lucide-react";
import { useState } from "react";

import { AreaTrendChart, BarComparisonChart, chartColors } from "@/components/charts";
import { PageHeader } from "@/components/layout/page-header";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { StatCard, StatCardSkeleton } from "@/components/shared/stat-card";
import { formatCurrency, formatNumber } from "@/lib/utils";
import { NewSalesOrderDialog } from "@/modules/sales/components/new-sales-order-dialog";

import { useDashboardOverview } from "../api";
import { LowStockCard } from "./low-stock-card";
import { RecentOrdersTable } from "./recent-orders-table";

const compactCurrency = (value: number) => formatCurrency(value, "USD", true);

export function DashboardOverview() {
  const query = useDashboardOverview();
  const [orderDialogOpen, setOrderDialogOpen] = useState(false);
  const { data, isPending, error, refetch, isRefetching } = query;
  const retry = () => void refetch();
  const kpis = data?.kpis;

  return (
    <>
      <PageHeader
        title="Dashboard"
        description="A snapshot of revenue, orders, stock and cash across the business."
        breadcrumbs={[{ label: "Home", href: "/dashboard" }, { label: "Dashboard" }]}
        actions={
          <>
            <Button variant="outline" onClick={retry} loading={isRefetching} disabled={isPending}>
              {isRefetching ? null : <RotateCw aria-hidden />}
              Refresh
            </Button>
            <Button onClick={() => setOrderDialogOpen(true)}>
              <Plus aria-hidden />
              New sales order
            </Button>
          </>
        }
      />

      {error && !isPending ? (
        <Alert
          tone="danger"
          title="Dashboard data couldn't be loaded"
          className="mb-6"
          action={
            <Button variant="outline" size="sm" onClick={retry} loading={isRefetching}>
              Try again
            </Button>
          }
        >
          Figures below may be missing. Check your connection and try again.
        </Alert>
      ) : null}

      <section aria-label="Key figures" className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {isPending ? (
          Array.from({ length: 4 }, (_, i) => <StatCardSkeleton key={i} />)
        ) : !kpis ? (
          ["Revenue (this month)", "Open sales orders", "Inventory value", "Overdue receivables"].map((label) => (
            <StatCard key={label} label={label} value="—" />
          ))
        ) : (
          <>
            <StatCard label="Revenue (this month)" value={formatCurrency(kpis.revenue)} icon={CircleDollarSign} change={kpis.revenueChange} />
            <StatCard label="Open sales orders" value={formatNumber(kpis.openOrders)} icon={ClipboardList} change={kpis.openOrdersChange} />
            <StatCard label="Inventory value" value={formatCurrency(kpis.inventoryValue)} icon={Boxes} change={kpis.inventoryValueChange} />
            <StatCard
              label="Overdue receivables"
              value={formatCurrency(kpis.overdueReceivables)}
              icon={ReceiptText}
              change={kpis.overdueReceivablesChange}
              invertTrend
            />
          </>
        )}
      </section>

      <section aria-label="Trends" className="mt-6 grid gap-6 xl:grid-cols-3">
        <AreaTrendChart
          className="xl:col-span-2"
          title="Revenue and expenses"
          description="Last 12 months"
          data={data?.cashflow}
          xKey="month"
          xLabel="Month"
          series={[
            { key: "revenue", label: "Revenue", color: chartColors[0] },
            { key: "expenses", label: "Expenses", color: chartColors[1] },
          ]}
          formatValue={(v) => formatCurrency(v)}
          formatAxis={compactCurrency}
          isLoading={isPending}
          error={error}
          onRetry={retry}
          isRetrying={isRefetching}
        />
        <BarComparisonChart
          title="Sales by category"
          description="This month"
          data={data?.categorySales}
          xKey="category"
          xLabel="Category"
          layout="horizontal"
          series={[{ key: "sales", label: "Sales", color: chartColors[0] }]}
          formatValue={(v) => formatCurrency(v)}
          formatAxis={compactCurrency}
          isLoading={isPending}
          error={error}
          onRetry={retry}
          isRetrying={isRefetching}
        />
      </section>

      <section aria-labelledby="recent-orders-heading" className="mt-6 grid gap-6 xl:grid-cols-3">
        <div className="min-w-0 xl:col-span-2">
          <h2 id="recent-orders-heading" className="mb-3 text-base font-semibold text-foreground">
            Recent sales orders
          </h2>
          <RecentOrdersTable
            data={data?.recentOrders}
            isLoading={isPending}
            error={error}
            onRetry={retry}
            isRetrying={isRefetching}
            onCreateOrder={() => setOrderDialogOpen(true)}
          />
        </div>
        <div className="xl:pt-9">
          <LowStockCard
            items={data?.lowStock}
            isLoading={isPending}
            error={error}
            onRetry={retry}
            isRetrying={isRefetching}
          />
        </div>
      </section>

      <NewSalesOrderDialog open={orderDialogOpen} onOpenChange={setOrderDialogOpen} />
    </>
  );
}
