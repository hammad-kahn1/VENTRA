import type { Metadata } from "next";

import { QuotationPrint } from "@/modules/sales/components/print-document";

export const metadata: Metadata = { title: "Print quotation" };

export default async function PrintQuotationPage(props: PageProps<"/print/quotations/[id]">) {
  const { id } = await props.params;
  return <QuotationPrint id={id} />;
}
