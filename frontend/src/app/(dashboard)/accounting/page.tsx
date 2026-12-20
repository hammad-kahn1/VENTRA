import type { Metadata } from "next";

import { ModulePlaceholder } from "@/components/shared/module-placeholder";
import { accountingModule } from "@/modules/accounting";

export const metadata: Metadata = { title: "Accounting" };

export default function AccountingPage() {
  return <ModulePlaceholder info={accountingModule} parent={{ label: "Finance" }} />;
}
