import type { Metadata } from "next";

import { InventoryView } from "@/modules/inventory/components/inventory-view";

export const metadata: Metadata = { title: "Inventory" };
// AuthGate intentionally withholds this protected page until the browser session is checked.
export const instant = false;

export default function InventoryPage() {
  return <InventoryView />;
}
