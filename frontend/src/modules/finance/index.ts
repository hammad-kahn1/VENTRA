import type { ModuleInfo } from "@/components/shared/module-placeholder";

export const financeModule: ModuleInfo = {
  title: "Finance",
  description: "Payments, cash position and receivables.",
  milestone: "Milestone 5",
  capabilities: [
    "Record customer payments and supplier payments",
    "See receivables and payables ageing",
    "Follow cash in and cash out by period",
    "Prevent duplicate payments with safe retries",
  ],
};
