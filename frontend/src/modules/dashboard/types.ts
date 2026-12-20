export interface DashboardKpis {
  revenue: number;
  revenueChange: number;
  openOrders: number;
  openOrdersChange: number;
  inventoryValue: number;
  inventoryValueChange: number;
  overdueReceivables: number;
  overdueReceivablesChange: number;
}

export interface MonthlyCashflow extends Record<string, unknown> {
  month: string;
  revenue: number;
  expenses: number;
}

export interface CategorySales extends Record<string, unknown> {
  category: string;
  sales: number;
}

export type OrderStatus = "Draft" | "Confirmed" | "Fulfilled" | "Cancelled";

export interface RecentOrder extends Record<string, unknown> {
  id: string;
  number: string;
  customer: string;
  date: string;
  total: number;
  status: OrderStatus;
}

export interface LowStockItem {
  sku: string;
  name: string;
  onHand: number;
  reorderPoint: number;
}

export interface DashboardData {
  kpis: DashboardKpis;
  cashflow: MonthlyCashflow[];
  categorySales: CategorySales[];
  recentOrders: RecentOrder[];
  lowStock: LowStockItem[];
}
