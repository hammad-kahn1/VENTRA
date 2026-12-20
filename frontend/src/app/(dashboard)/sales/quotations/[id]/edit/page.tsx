import type { Metadata } from "next";

import { QuotationEdit } from "@/modules/sales/components/quotations/quotation-edit";

export const metadata: Metadata = { title: "Edit quotation" };

export default async function EditQuotationPage(props: PageProps<"/sales/quotations/[id]/edit">) {
  const { id } = await props.params;
  return <QuotationEdit id={id} />;
}
