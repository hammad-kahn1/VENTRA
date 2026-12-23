"use client";

import { useMemo, useState } from "react";

import { AreaTrendChart, BarComparisonChart } from "@/components/charts";
import { chartColors } from "@/components/charts/chart-primitives";
import { PageHeader } from "@/components/layout/page-header";
import { useAuth } from "@/components/shared/auth-provider";
import { DateRangeFilter, rangeForPreset, type DateRange } from "@/components/shared/date-range-filter";
import { RequirePermission } from "@/components/shared/require-permission";
import { useInventoryReport, useReport } from "@/lib/api/resources";
import type { PurchasesReport, SalesReport } from "@/lib/api/types";
import { formatCompactCurrency, formatCurrency, formatQuantity } from "@/lib/utils";

import { bucketize } from "../buckets";

const currency = (value: number) => formatCurrency(value);
const compactCurrency = (value: number) => formatCompactCurrency(value);

export function AnalyticsView() {
  const { can } = useAuth();
  const [preset, setPreset] = useState("90");
  const [range, setRange] = useState<DateRange>(() => rangeForPreset("90"));
  const sales = useReport<SalesReport>("sales", "reports:sales:read", range);
  const purchases = useReport<PurchasesReport>("purchases", "reports:purchases:read", range);
  const inventory = useInventoryReport(range);

  const salesSeries = useMemo(
    () =>
      bucketize(sales.data?.by_date ?? [], range, [
        { key: "revenue", value: (row) => Number(row.fulfilled_order_revenue) },
        { key: "invoiced", value: (row) => Number(row.invoice_total) },
      ]),
    [sales.data, range],
  );
  const purchaseSeries = useMemo(
    () =>
      bucketize(purchases.data?.by_date ?? [], range, [
        { key: "ordered", value: (row) => Number(row.purchase_order_total) },
        { key: "billed", value: (row) => Number(row.supplier_bill_total) },
      ]),
    [purchases.data, range],
  );
  const comparison = useMemo(() => {
    if (!sales.data || !purchases.data) return undefined;
    const bought = new Map(purchaseSeries.map((row) => [row.period, row.billed as number]));
    return salesSeries.map((row) => ({ period: row.period, invoiced: row.invoiced as number, billed: bought.get(row.period) ?? 0 }));
  }, [sales.data, purchases.data, salesSeries, purchaseSeries]);

  const topMovers = useMemo(
    () =>
      [...(inventory.data?.movements ?? [])]
        .sort((a, b) => Number(b.stock_out_quantity) - Number(a.stock_out_quantity))
        .filter((row) => Number(row.stock_out_quantity) > 0)
        .slice(0, 8)
        .map((row) => ({ product: row.sku, out: Number(row.stock_out_quantity), in: Number(row.stock_in_quantity) })),
    [inventory.data],
  );
  const lowStock = useMemo(
    () =>
      (inventory.data?.stock_items ?? [])
        .filter((row) => row.is_low_stock || Number(row.quantity) <= 0)
        .slice(0, 8)
        .map((row) => ({ product: row.sku, onHand: Number(row.quantity), reorder: Number(row.reorder_level ?? 0) })),
    [inventory.data],
  );

  return (
    <>
      <PageHeader
        title="Analytics"
        description="Trends in sales, purchasing and stock, drawn from posted records."
        breadcrumbs={[{ label: "Home", href: "/dashboard" }, { label: "Analytics" }]}
        actions={<DateRangeFilter preset={preset} range={range} onChange={(nextPreset, nextRange) => { setPreset(nextPreset); setRange(nextRange); }} />}
      />
      <RequirePermission any={["reports:sales:read", "reports:purchases:read", "reports:inventory:read"]}>
        <div className="grid gap-6 xl:grid-cols-2">
          {can("reports:sales:read") ? (
            <AreaTrendChart
              title="Sales"
              description="Revenue from fulfilled orders and amounts invoiced."
              data={salesSeries}
              xKey="period"
              series={[
                { key: "revenue", label: "Revenue", color: chartColors[0] },
                { key: "invoiced", label: "Invoiced", color: chartColors[1] },
              ]}
              formatValue={currency}
              formatAxis={compactCurrency}
              isLoading={sales.isPending}
              error={sales.error}
              onRetry={() => void sales.refetch()}
              className="xl:col-span-2"
            />
          ) : null}
          {can("reports:purchases:read") ? (
            <BarComparisonChart
              title="Purchasing"
              description="Purchase orders placed and supplier bills recorded."
              data={purchaseSeries}
              xKey="period"
              series={[
                { key: "ordered", label: "Ordered", color: chartColors[0] },
                { key: "billed", label: "Billed", color: chartColors[1] },
              ]}
              formatValue={currency}
              formatAxis={compactCurrency}
              isLoading={purchases.isPending}
              error={purchases.error}
              onRetry={() => void purchases.refetch()}
            />
          ) : null}
          {can("reports:sales:read") && can("reports:purchases:read") ? (
            <BarComparisonChart
              title="Billed in vs billed out"
              description="Customer invoices compared with supplier bills."
              data={comparison}
              xKey="period"
              series={[
                { key: "invoiced", label: "Customer invoices", color: chartColors[0] },
                { key: "billed", label: "Supplier bills", color: chartColors[2] },
              ]}
              formatValue={currency}
              formatAxis={compactCurrency}
              isLoading={sales.isPending || purchases.isPending}
              error={sales.error ?? purchases.error}
            />
          ) : null}
          {can("reports:inventory:read") ? (
            <>
              <BarComparisonChart
                title="Fastest-moving products"
                description="Units shipped or written off in the period, top eight."
                data={topMovers}
                xKey="product"
                xLabel="SKU"
                layout="horizontal"
                series={[
                  { key: "out", label: "Stock out", color: chartColors[0] },
                  { key: "in", label: "Stock in", color: chartColors[1] },
                ]}
                formatValue={formatQuantity}
                isLoading={inventory.isPending}
                error={inventory.error}
                onRetry={() => void inventory.refetch()}
              />
              <BarComparisonChart
                title="Products at or below reorder level"
                description="Stock on hand today against each product’s reorder level."
                data={lowStock}
                xKey="product"
                xLabel="SKU"
                layout="horizontal"
                series={[
                  { key: "onHand", label: "On hand", color: chartColors[0] },
                  { key: "reorder", label: "Reorder level", color: chartColors[3] },
                ]}
                formatValue={formatQuantity}
                isLoading={inventory.isPending}
                error={inventory.error}
                onRetry={() => void inventory.refetch()}
              />
            </>
          ) : null}
        </div>
      </RequirePermission>
    </>
  );
}
