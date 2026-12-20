import type { Metadata } from "next";

import { ModulePlaceholder } from "@/components/shared/module-placeholder";
import { hrModule } from "@/modules/hr";

export const metadata: Metadata = { title: "HR" };

export default function HrPage() {
  return <ModulePlaceholder info={hrModule} />;
}
