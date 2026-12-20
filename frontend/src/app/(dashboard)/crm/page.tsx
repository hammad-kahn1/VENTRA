import type { Metadata } from "next";

import { CustomersView } from "@/modules/crm/components/customers-view";

export const metadata: Metadata = { title: "CRM" };

export default function CrmPage() {
  return <CustomersView />;
}
