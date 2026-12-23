import type { Metadata } from "next";

import { PurchasesView } from "@/modules/purchases/components/purchases-view";

export const metadata: Metadata = { title: "Purchasing" };
// AuthGate intentionally withholds this protected page until the browser session is checked.
export const instant = false;

export default function PurchasesPage() {
  return <PurchasesView />;
}
