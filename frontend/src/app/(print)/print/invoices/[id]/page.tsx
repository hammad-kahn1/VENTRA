import type { Metadata } from "next";

import { InvoicePrint } from "@/modules/sales/components/print-document";

export const metadata: Metadata = { title: "Print invoice" };

export default async function PrintInvoicePage(props: PageProps<"/print/invoices/[id]">) {
  const { id } = await props.params;
  return <InvoicePrint id={id} />;
}
