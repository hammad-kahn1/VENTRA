import type { Metadata } from "next";

import { CustomersView } from "@/modules/crm/components/customers-view";

export const metadata: Metadata = { title: "CRM" };
// AuthGate intentionally withholds this protected page until the browser session is checked.
export const instant = false;

export default function CrmPage() {
  return <CustomersView />;
}
