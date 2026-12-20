import type { ModuleInfo } from "@/components/shared/module-placeholder";

export const accountingModule: ModuleInfo = {
  title: "Accounting",
  description: "Invoices, supplier bills and the general ledger.",
  milestone: "Milestone 5",
  capabilities: [
    "Issue customer invoices from sales orders",
    "Record supplier bills against purchase orders",
    "Track balances due and overdue documents",
    "Keep an auditable history of every posting",
  ],
};
