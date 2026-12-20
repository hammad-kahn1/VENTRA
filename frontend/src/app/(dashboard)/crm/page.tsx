import type { Metadata } from "next";

import { ModulePlaceholder } from "@/components/shared/module-placeholder";

export const metadata: Metadata = { title: "CRM" };

export default function CrmPage() {
  return (
    <ModulePlaceholder
      info={{
        title: "CRM",
        description: "Customer relationships and account history in one place.",
        capabilities: ["Manage customer accounts", "Review contacts and account activity"],
        milestone: "Upcoming milestone",
      }}
    />
  );
}
