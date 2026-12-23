import type { Metadata } from "next";

import { ReportsView } from "@/modules/reports/components/reports-view";

export const metadata: Metadata = { title: "Reports" };
// AuthGate intentionally withholds this protected page until the browser session is checked.
export const instant = false;

export default function ReportsPage() {
  return <ReportsView />;
}
