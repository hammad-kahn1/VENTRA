import type { Metadata } from "next";

import { SalesOverview } from "@/modules/sales/components/sales-overview";

export const metadata: Metadata = { title: "Sales" };

export default function SalesPage() {
  return <SalesOverview />;
}
