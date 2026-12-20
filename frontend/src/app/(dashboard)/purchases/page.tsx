import type { Metadata } from "next";

import { ModulePlaceholder } from "@/components/shared/module-placeholder";
import { purchasesModule } from "@/modules/purchases";

export const metadata: Metadata = { title: "Purchasing" };

export default function PurchasesPage() {
  return <ModulePlaceholder info={purchasesModule} />;
}
