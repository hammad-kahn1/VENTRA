import type { Metadata } from "next";

import { SalesView } from "@/modules/sales/components/sales-view";

export const metadata: Metadata = { title: "Sales" };
// AuthGate intentionally withholds this protected page until the browser session is checked.
export const instant = false;

export default function SalesPage() {
  return <SalesView />;
}
