import type { Metadata } from "next";

import { ModulePlaceholder } from "@/components/shared/module-placeholder";
import { reportsModule } from "@/modules/reports";

export const metadata: Metadata = { title: "Reports" };

export default function ReportsPage() {
  return <ModulePlaceholder info={reportsModule} parent={{ label: "Reports & Analytics" }} />;
}
