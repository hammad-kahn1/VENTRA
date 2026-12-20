import type { Metadata } from "next";

import { ModulePlaceholder } from "@/components/shared/module-placeholder";
import { analyticsModule } from "@/modules/reports";

export const metadata: Metadata = { title: "Analytics" };

export default function AnalyticsPage() {
  return <ModulePlaceholder info={analyticsModule} parent={{ label: "Reports & Analytics" }} />;
}
