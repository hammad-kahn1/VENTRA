import type { Metadata } from "next";

import { ModulePlaceholder } from "@/components/shared/module-placeholder";
import { salesModule } from "@/modules/sales";

export const metadata: Metadata = { title: "Sales" };

export default function SalesPage() {
  return <ModulePlaceholder info={salesModule} />;
}
