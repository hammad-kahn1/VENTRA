import type { ModuleInfo } from "@/components/shared/module-placeholder";

export const reportsModule: ModuleInfo = {
  title: "Reports",
  description: "Financial statements and operational reports.",
  milestone: "Milestone 5",
  capabilities: [
    "Sales, purchasing and inventory reports",
    "Receivables and payables summaries",
    "Filter any report by date range",
    "Export reports to CSV",
  ],
};

export const analyticsModule: ModuleInfo = {
  title: "Analytics",
  description: "Trends and performance across modules.",
  milestone: "Milestone 5",
  capabilities: [
    "Revenue, margin and cash trends over time",
    "Top customers, products and suppliers",
    "Compare periods side by side",
    "Drill down from a chart to the records behind it",
  ],
};
