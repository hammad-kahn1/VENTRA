import type { Metadata } from "next";

import { PageHeader } from "@/components/layout/page-header";
import { QuotationForm } from "@/modules/sales/components/quotations/quotation-form";

export const metadata: Metadata = { title: "New quotation" };

export default async function NewQuotationPage(props: PageProps<"/sales/quotations/new">) {
  const { customer } = await props.searchParams;
  return (
    <>
      <PageHeader
        title="New quotation"
        description="It is saved as a draft. You can edit it until you mark it as sent."
        breadcrumbs={[
          { label: "Home", href: "/dashboard" },
          { label: "Sales", href: "/sales" },
          { label: "Quotations", href: "/sales/quotations" },
          { label: "New" },
        ]}
      />
      <QuotationForm customerId={typeof customer === "string" ? customer : undefined} />
    </>
  );
}
