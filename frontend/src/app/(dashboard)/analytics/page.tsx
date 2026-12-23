import type { Metadata } from "next";

import { AnalyticsView } from "@/modules/reports/components/analytics-view";

export const metadata: Metadata = { title: "Analytics" };
// AuthGate intentionally withholds this protected page until the browser session is checked.
export const instant = false;

export default function AnalyticsPage() {
  return <AnalyticsView />;
}
