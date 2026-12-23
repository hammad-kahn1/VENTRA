import type { Metadata } from "next";

import { FinanceView } from "@/modules/finance/components/finance-view";

export const metadata: Metadata = { title: "Finance" };
// AuthGate intentionally withholds this protected page until the browser session is checked.
export const instant = false;

export default function FinancePage() {
  return <FinanceView />;
}
