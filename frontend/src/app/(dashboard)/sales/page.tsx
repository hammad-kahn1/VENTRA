import type { Metadata } from "next";

import { SalesOverview } from "@/modules/sales/components/sales-overview";

export const metadata: Metadata = { title: "Sales" };
// AuthGate intentionally withholds this protected page until the browser session is checked.
export const instant = false;

export default function SalesPage() {
  return <SalesOverview />;
}
