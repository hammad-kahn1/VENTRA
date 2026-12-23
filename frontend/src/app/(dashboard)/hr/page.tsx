import type { Metadata } from "next";

import { HrView } from "@/modules/hr/components/hr-view";

export const metadata: Metadata = { title: "HR" };
// AuthGate intentionally withholds this protected page until the browser session is checked.
export const instant = false;

export default function HrPage() {
  return <HrView />;
}
