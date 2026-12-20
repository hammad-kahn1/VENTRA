"use client";

import Link from "next/link";

import { PageHeader } from "@/components/layout/page-header";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";

import { useQuotation } from "../../api";
import { DocumentError, DocumentSkeleton } from "../document";
import { quotationStatusLabels } from "../status";
import { QuotationForm } from "./quotation-form";

export function QuotationEdit({ id }: { id: string }) {
  const query = useQuotation(id);
  if (query.isPending) return <DocumentSkeleton />;
  if (query.isError || !query.data) {
    return (
      <DocumentError
        error={query.error}
        onRetry={() => void query.refetch()}
        retrying={query.isRefetching}
        backHref="/sales/quotations"
        backLabel="Back to quotations"
      />
    );
  }
  const quotation = query.data;

  return (
    <>
      <PageHeader
        title={`Edit quotation ${quotation.quote_number}`}
        breadcrumbs={[
          { label: "Home", href: "/dashboard" },
          { label: "Sales", href: "/sales" },
          { label: "Quotations", href: "/sales/quotations" },
          { label: quotation.quote_number, href: `/sales/quotations/${quotation.id}` },
          { label: "Edit" },
        ]}
      />
      {quotation.status === "draft" ? (
        <QuotationForm quotation={quotation} />
      ) : (
        <Alert
          tone="info"
          title={`This quotation is ${quotationStatusLabels[quotation.status].toLowerCase()}`}
          action={
            <Button variant="outline" size="sm" asChild>
              <Link href={`/sales/quotations/${quotation.id}`}>Back to the quotation</Link>
            </Button>
          }
        >
          Only draft quotations can be edited. Create a new quotation to change the offer.
        </Alert>
      )}
    </>
  );
}
