import type { Metadata } from "next";

import { QuotationDetail } from "@/modules/sales/components/quotations/quotation-detail";

export const metadata: Metadata = { title: "Quotation" };

export default async function QuotationPage(props: PageProps<"/sales/quotations/[id]">) {
  const { id } = await props.params;
  return <QuotationDetail id={id} />;
}
