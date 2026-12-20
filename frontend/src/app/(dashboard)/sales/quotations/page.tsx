import { Plus } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";

import { PageHeader } from "@/components/layout/page-header";
import { Button } from "@/components/ui/button";
import { QuotationsTable } from "@/modules/sales/components/quotations/quotations-table";

export const metadata: Metadata = { title: "Quotations" };

export default function QuotationsPage() {
  return (
    <>
      <PageHeader
        title="Quotations"
        description="Price offers to customers. Accepted quotations become sales orders."
        breadcrumbs={[{ label: "Home", href: "/dashboard" }, { label: "Sales", href: "/sales" }, { label: "Quotations" }]}
        actions={
          <Button asChild>
            <Link href="/sales/quotations/new">
              <Plus aria-hidden />
              New quotation
            </Link>
          </Button>
        }
      />
      <QuotationsTable />
    </>
  );
}
