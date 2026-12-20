import type { Metadata } from "next";

import { PageHeader } from "@/components/layout/page-header";
import { InvoicesTable } from "@/modules/sales/components/invoices/invoices-table";

export const metadata: Metadata = { title: "Invoices" };

export default function InvoicesPage() {
  return (
    <>
      <PageHeader
        title="Invoices"
        description="Created from fulfilled orders. Issue them, then record full or partial payments."
        breadcrumbs={[{ label: "Home", href: "/dashboard" }, { label: "Sales", href: "/sales" }, { label: "Invoices" }]}
      />
      <InvoicesTable />
    </>
  );
}
