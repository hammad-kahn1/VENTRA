import type { DashboardData } from "./types";

/** Demo data shown until the dashboard is wired to /reports endpoints. */
export const demoDashboard: DashboardData = {
  kpis: {
    revenue: 486_250,
    revenueChange: 0.124,
    openOrders: 64,
    openOrdersChange: 0.051,
    inventoryValue: 1_284_900,
    inventoryValueChange: -0.023,
    overdueReceivables: 38_420,
    overdueReceivablesChange: -0.087,
  },
  cashflow: [
    { month: "Jan", revenue: 312_000, expenses: 241_000 },
    { month: "Feb", revenue: 298_500, expenses: 236_400 },
    { month: "Mar", revenue: 341_200, expenses: 252_900 },
    { month: "Apr", revenue: 356_800, expenses: 260_100 },
    { month: "May", revenue: 372_400, expenses: 271_300 },
    { month: "Jun", revenue: 365_900, expenses: 268_700 },
    { month: "Jul", revenue: 389_300, expenses: 279_500 },
    { month: "Aug", revenue: 402_700, expenses: 284_200 },
    { month: "Sep", revenue: 418_100, expenses: 291_800 },
    { month: "Oct", revenue: 433_600, expenses: 298_400 },
    { month: "Nov", revenue: 432_500, expenses: 301_900 },
    { month: "Dec", revenue: 486_250, expenses: 322_600 },
  ],
  categorySales: [
    { category: "Hardware", sales: 168_400 },
    { category: "Electrical", sales: 121_900 },
    { category: "Safety gear", sales: 84_300 },
    { category: "Tools", sales: 69_750 },
    { category: "Packaging", sales: 41_900 },
  ],
  recentOrders: [
    { id: "so-1", number: "SO-2041", customer: "Northwind Traders", date: "2026-12-18", total: 18_420, status: "Confirmed" },
    { id: "so-2", number: "SO-2040", customer: "Contoso Ltd", date: "2026-12-18", total: 7_960, status: "Fulfilled" },
    { id: "so-3", number: "SO-2039", customer: "Fabrikam Inc", date: "2026-12-17", total: 32_115, status: "Confirmed" },
    { id: "so-4", number: "SO-2038", customer: "Adventure Works", date: "2026-12-16", total: 4_380, status: "Draft" },
    { id: "so-5", number: "SO-2037", customer: "Litware Partners", date: "2026-12-16", total: 12_640, status: "Fulfilled" },
    { id: "so-6", number: "SO-2036", customer: "Tailspin Supply", date: "2026-12-15", total: 2_150, status: "Cancelled" },
    { id: "so-7", number: "SO-2035", customer: "Proseware Group", date: "2026-12-14", total: 9_870, status: "Fulfilled" },
    { id: "so-8", number: "SO-2034", customer: "Wide World Importers", date: "2026-12-13", total: 21_300, status: "Confirmed" },
    { id: "so-9", number: "SO-2033", customer: "Blue Yonder Freight", date: "2026-12-12", total: 6_420, status: "Fulfilled" },
    { id: "so-10", number: "SO-2032", customer: "Coho Builders", date: "2026-12-11", total: 15_780, status: "Fulfilled" },
    { id: "so-11", number: "SO-2031", customer: "Alpine Ski House", date: "2026-12-10", total: 3_240, status: "Draft" },
    { id: "so-12", number: "SO-2030", customer: "Trey Research", date: "2026-12-09", total: 11_060, status: "Fulfilled" },
  ],
  lowStock: [
    { sku: "HW-M8-BRK", name: "Steel bracket M8", onHand: 14, reorderPoint: 50 },
    { sku: "EL-CBL-25", name: "Copper cable 2.5mm (100m)", onHand: 6, reorderPoint: 20 },
    { sku: "SF-GLV-L", name: "Cut-resistant gloves, L", onHand: 22, reorderPoint: 40 },
    { sku: "PK-BOX-M", name: "Corrugated box, medium", onHand: 0, reorderPoint: 200 },
  ],
};

export const emptyDashboard: DashboardData = {
  kpis: {
    revenue: 0,
    revenueChange: 0,
    openOrders: 0,
    openOrdersChange: 0,
    inventoryValue: 0,
    inventoryValueChange: 0,
    overdueReceivables: 0,
    overdueReceivablesChange: 0,
  },
  cashflow: [],
  categorySales: [],
  recentOrders: [],
  lowStock: [],
};
