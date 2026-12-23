import type { Metadata } from "next";

import { DashboardView } from "@/modules/dashboard/components/dashboard-view";

export const metadata: Metadata = { title: "Dashboard" };
// AuthGate intentionally withholds this protected page until the browser session is checked.
export const instant = false;

export default function DashboardPage() {
  return <DashboardView />;
}
