import type { Metadata } from "next";

import { AccountingView } from "@/modules/accounting/components/accounting-view";

export const metadata: Metadata = { title: "Accounting" };
// AuthGate intentionally withholds this protected page until the browser session is checked.
export const instant = false;

export default function AccountingPage() {
  return <AccountingView />;
}
