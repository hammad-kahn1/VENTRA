import type { Metadata } from "next";

import { InvoiceDetail } from "@/modules/sales/components/invoices/invoice-detail";

export const metadata: Metadata = { title: "Invoice" };

export default async function InvoicePage(props: PageProps<"/sales/invoices/[id]">) {
  const { id } = await props.params;
  return <InvoiceDetail id={id} />;
}
