"use client";

import { useQuery, useQueryClient, type QueryKey } from "@tanstack/react-query";
import * as React from "react";

import { useAuth } from "@/components/shared/auth-provider";

import { apiFetch } from "./client";
import { fetchAll } from "./fetch-all";
import type {
  Customer,
  Department,
  Employee,
  GoodsReceipt,
  InventoryBalance,
  InventoryReport,
  InventoryTransaction,
  Invoice,
  LeaveRequest,
  Payment,
  Product,
  ProductCategory,
  Project,
  PurchaseOrder,
  Quotation,
  Role,
  SalesOrder,
  Supplier,
  SupplierBill,
  SupplierPayment,
  Unit,
  UserAccount,
} from "./types";

/** Query keys shared by every module so one mutation refreshes every view of a record type. */
export const keys = {
  customers: ["customers"] as const,
  suppliers: ["suppliers"] as const,
  products: ["products"] as const,
  categories: ["product-categories"] as const,
  units: ["units"] as const,
  balances: ["inventory", "balances"] as const,
  transactions: ["inventory", "transactions"] as const,
  quotations: ["quotations"] as const,
  salesOrders: ["sales-orders"] as const,
  invoices: ["invoices"] as const,
  payments: ["payments"] as const,
  purchaseOrders: ["purchase-orders"] as const,
  goodsReceipts: ["goods-receipts"] as const,
  supplierBills: ["supplier-bills"] as const,
  supplierPayments: ["supplier-payments"] as const,
  users: ["users"] as const,
  roles: ["roles"] as const,
  departments: ["hr", "departments"] as const,
  employees: ["hr", "employees"] as const,
  leave: ["hr", "leave"] as const,
  projects: ["projects"] as const,
  reports: ["reports"] as const,
  dashboard: ["dashboard"] as const,
};

function useList<T>(key: QueryKey, path: string, permissions: string[] | null, params = {}) {
  const { can } = useAuth();
  return useQuery({
    queryKey: [...key, params],
    queryFn: () => fetchAll<T>(path, params),
    enabled: permissions === null || can(...permissions),
  });
}

// Catalog data is reference data every signed-in employee may read.
export const useProducts = () => useList<Product>(keys.products, "products", null);
export const useCategories = () => useList<ProductCategory>(keys.categories, "product-categories", null);
export const useUnits = () => useList<Unit>(keys.units, "units", null);

export const useCustomers = () => useList<Customer>(keys.customers, "customers", ["customers:read"]);
export const useSuppliers = () => useList<Supplier>(keys.suppliers, "suppliers", ["suppliers:read"]);
export const useQuotations = () => useList<Quotation>(keys.quotations, "quotations", ["quotations:read"]);
export const useSalesOrders = () => useList<SalesOrder>(keys.salesOrders, "sales-orders", ["sales_orders:read"]);
export const useInvoices = () => useList<Invoice>(keys.invoices, "invoices", ["invoices:read"]);
export const usePayments = () => useList<Payment>(keys.payments, "payments", ["payments:read"]);
export const usePurchaseOrders = () =>
  useList<PurchaseOrder>(keys.purchaseOrders, "purchase-orders", ["purchase_orders:read"]);
export const useGoodsReceipts = () =>
  useList<GoodsReceipt>(keys.goodsReceipts, "goods-receipts", ["goods_receipts:read"]);
export const useSupplierBills = () =>
  useList<SupplierBill>(keys.supplierBills, "supplier-bills", ["supplier_bills:read"]);
export const useSupplierPayments = () =>
  useList<SupplierPayment>(keys.supplierPayments, "supplier-payments", ["supplier_payments:read"]);
export const useInventoryTransactions = () =>
  useList<InventoryTransaction>(keys.transactions, "inventory/transactions", ["inventory:read"]);
export const useUsers = () => useList<UserAccount>(keys.users, "users", ["users:read"]);
export const useDepartments = () => useList<Department>(keys.departments, "hr/departments", ["hr:read"]);
export const useEmployees = () => useList<Employee>(keys.employees, "hr/employees", ["hr:read"]);
export const useLeaveRequests = () => useList<LeaveRequest>(keys.leave, "hr/leave-requests", ["hr:read"]);
export const useProjects = () => useList<Project>(keys.projects, "projects", ["projects:read"]);

export function useInventoryBalances() {
  const { can } = useAuth();
  return useQuery({
    queryKey: [...keys.balances],
    // The balances endpoint pages up to 500 rows at a time.
    queryFn: async () => {
      const rows: InventoryBalance[] = [];
      for (let offset = 0; offset < 50_000; offset += 500) {
        const page = await apiFetch<InventoryBalance[]>("inventory/balances", {
          cache: "no-store",
          query: { limit: 500, offset },
        });
        rows.push(...page);
        if (page.length < 500) break;
      }
      return rows;
    },
    enabled: can("inventory:read"),
  });
}

export function useRoles() {
  const { can } = useAuth();
  return useQuery({
    queryKey: [...keys.roles],
    queryFn: () => apiFetch<Role[]>("roles", { cache: "no-store" }),
    enabled: can("rbac:manage"),
  });
}

/** Invalidates several record types at once after a mutation. */
export function useInvalidate() {
  const queryClient = useQueryClient();
  return React.useCallback(
    (...queryKeys: QueryKey[]) =>
      Promise.all(queryKeys.map((queryKey) => queryClient.invalidateQueries({ queryKey }))),
    [queryClient],
  );
}

/** id → label lookup for showing related records in tables. */
export function useLookup<T extends { id: string }>(rows: T[] | undefined, label: (row: T) => string) {
  return React.useMemo(() => new Map((rows ?? []).map((row) => [row.id, label(row)])), [rows, label]);
}

export interface ReportRange {
  start_date: string;
  end_date: string;
}

function rangeQuery(range: ReportRange) {
  return {
    ...(range.start_date ? { start_date: range.start_date } : {}),
    ...(range.end_date ? { end_date: range.end_date } : {}),
  };
}

const validRange = (range: ReportRange) => !(range.start_date && range.end_date && range.start_date > range.end_date);

/** A date-filtered report; disabled while the range is invalid or the permission is missing. */
export function useReport<T>(path: string, permission: string, range: ReportRange) {
  const { can } = useAuth();
  return useQuery({
    queryKey: [...keys.reports, path, range],
    queryFn: () => apiFetch<T>(`reports/${path}`, { cache: "no-store", query: rangeQuery(range) }),
    enabled: can(permission) && validRange(range),
  });
}

/** The inventory report pages its stock and movement lists; this gathers every page. */
export function useInventoryReport(range: ReportRange) {
  const { can } = useAuth();
  return useQuery({
    queryKey: [...keys.reports, "inventory", range],
    queryFn: async () => {
      const pages: InventoryReport[] = [];
      for (let offset = 0; offset < 5_000; offset += 100) {
        const page = await apiFetch<InventoryReport>("reports/inventory", {
          cache: "no-store",
          query: { ...rangeQuery(range), limit: 100, offset },
        });
        pages.push(page);
        if (page.stock_items.length < 100 && page.movements.length < 100) break;
      }
      return {
        ...pages[0],
        stock_items: pages.flatMap((page) => page.stock_items),
        movements: pages.flatMap((page) => page.movements),
      };
    },
    enabled: can("reports:inventory:read") && validRange(range),
  });
}
