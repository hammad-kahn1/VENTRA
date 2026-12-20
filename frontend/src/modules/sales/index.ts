import type { ModuleInfo } from "@/components/shared/module-placeholder";

export const salesModule: ModuleInfo = {
  title: "Sales",
  description: "Quotations, sales orders and fulfilment.",
  milestone: "Milestone 4",
  capabilities: [
    "Create quotations and convert them to sales orders",
    "Confirm, fulfil and cancel orders with stock checks",
    "Track order status from draft to delivered",
    "Invoice fulfilled orders in one step",
  ],
};
