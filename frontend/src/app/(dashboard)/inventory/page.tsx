import type { Metadata } from "next";

import { ModulePlaceholder } from "@/components/shared/module-placeholder";
import { inventoryModule } from "@/modules/inventory";

export const metadata: Metadata = { title: "Inventory" };

export default function InventoryPage() {
  return <ModulePlaceholder info={inventoryModule} />;
}
