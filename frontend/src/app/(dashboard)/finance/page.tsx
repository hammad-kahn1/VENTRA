import type { Metadata } from "next";

import { ModulePlaceholder } from "@/components/shared/module-placeholder";
import { financeModule } from "@/modules/finance";

export const metadata: Metadata = { title: "Finance" };

export default function FinancePage() {
  return <ModulePlaceholder info={financeModule} parent={{ label: "Finance" }} />;
}
