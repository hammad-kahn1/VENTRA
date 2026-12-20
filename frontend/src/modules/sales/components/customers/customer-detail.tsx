"use client";

import { Ban, Pencil, Plus } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { Tabs } from "@/components/navigation/tabs";
import { DetailList } from "@/components/shared/detail-panel";
import { StatCard, StatCardSkeleton } from "@/components/shared/stat-card";
import { StatusBadge } from "@/components/shared/status-badge";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { isForbidden, toNumber } from "@/lib/api";
import { formatCurrency, formatDate, formatNumber } from "@/lib/utils";

import { useCustomer, useCustomerInvoices } from "../../api";
import type { Invoice } from "../../types";
import { DocumentError, DocumentLayout, DocumentSkeleton, SummaryCard } from "../document";
import { InvoicesTable } from "../invoices/invoices-table";
import { OrdersTable } from "../orders/orders-table";
import { QuotationsTable } from "../quotations/quotations-table";
import { isOverdue } from "../status";
import { CustomerFormDrawer } from "./customer-form-drawer";
import { DeactivateCustomerDialog } from "./deactivate-customer-dialog";

function balanceOf(invoices: Invoice[]) {
  const open = invoices.filter(
    (invoice) => (invoice.status === "issued" || invoice.status === "partially_paid") && toNumber(invoice.outstanding_amount) > 0,
  );
  const overdue = open.filter(isOverdue);
  const sum = (list: Invoice[]) => list.reduce((total, invoice) => total + toNumber(invoice.outstanding_amount), 0);
  return { owed: sum(open), overdue: sum(overdue), openCount: open.length };
}

function Balance({ customerId }: { customerId: string }) {
  const invoices = useCustomerInvoices(customerId);
  if (invoices.isPending) {
    return (
      <div className="grid gap-4 sm:grid-cols-3">
        {Array.from({ length: 3 }, (_, i) => (
          <StatCardSkeleton key={i} />
        ))}
      </div>
    );
  }
  if (invoices.isError) {
    return (
      <Alert tone={isForbidden(invoices.error) ? "info" : "danger"} title="Balance unavailable">
        {isForbidden(invoices.error)
          ? "You don't have permission to see invoices."
          : "The customer's invoices couldn't be loaded. Refresh the page to try again."}
      </Alert>
    );
  }
  const { owed, overdue, openCount } = balanceOf(invoices.data);
  return (
    <section aria-label="Balance" className="space-y-2">
      <div className="grid gap-4 sm:grid-cols-3">
        <StatCard label="Outstanding balance" value={formatCurrency(owed)} />
        <StatCard label="Overdue" value={formatCurrency(overdue)} />
        <StatCard label="Open invoices" value={formatNumber(openCount)} />
      </div>
      {invoices.data.length === 100 ? (
        <p className="text-xs text-muted-foreground">Based on the customer&apos;s 100 most recent invoices.</p>
      ) : null}
    </section>
  );
}

export function CustomerDetail({ id }: { id: string }) {
  const query = useCustomer(id);
  const [editOpen, setEditOpen] = useState(false);
  const [deactivateOpen, setDeactivateOpen] = useState(false);
  const customer = query.data;

  if (query.isPending) return <DocumentSkeleton />;
  if (query.isError || !customer) {
    return (
      <DocumentError
        error={query.error}
        onRetry={() => void query.refetch()}
        retrying={query.isRefetching}
        backHref="/sales/customers"
        backLabel="Back to customers"
      />
    );
  }

  return (
    <>
      <PageHeader
        title={customer.name}
        description={customer.contact_person ?? customer.email ?? undefined}
        breadcrumbs={[
          { label: "Home", href: "/dashboard" },
          { label: "Sales", href: "/sales" },
          { label: "Customers", href: "/sales/customers" },
          { label: customer.name },
        ]}
        actions={
          <>
            {customer.is_active ? (
              <Button variant="outline" className="text-danger hover:bg-danger-soft" onClick={() => setDeactivateOpen(true)}>
                <Ban aria-hidden />
                Deactivate
              </Button>
            ) : null}
            <Button variant="outline" onClick={() => setEditOpen(true)}>
              <Pencil aria-hidden />
              Edit
            </Button>
            {customer.is_active ? (
              <Button asChild>
                <Link href={`/sales/quotations/new?customer=${customer.id}`}>
                  <Plus aria-hidden />
                  New quotation
                </Link>
              </Button>
            ) : null}
          </>
        }
      />

      <div className="space-y-6">
        <Balance customerId={customer.id} />

        <DocumentLayout
          main={
            <Tabs
              label="Customer documents"
              items={[
                { value: "quotations", label: "Quotations", content: <QuotationsTable customerId={customer.id} /> },
                { value: "orders", label: "Sales orders", content: <OrdersTable customerId={customer.id} /> },
                { value: "invoices", label: "Invoices", content: <InvoicesTable customerId={customer.id} /> },
              ]}
            />
          }
          aside={
            <SummaryCard title="Profile">
              <DetailList
                items={[
                  { label: "Status", value: <StatusBadge status={customer.is_active ? "Active" : "Inactive"} /> },
                  { label: "Contact", value: customer.contact_person ?? "—" },
                  {
                    label: "Email",
                    value: customer.email ? (
                      <a className="text-primary underline-offset-4 hover:underline" href={`mailto:${customer.email}`}>
                        {customer.email}
                      </a>
                    ) : (
                      "—"
                    ),
                  },
                  { label: "Phone", value: customer.phone ?? "—" },
                  { label: "Billing address", value: <span className="whitespace-pre-line">{customer.billing_address ?? "—"}</span> },
                  { label: "Shipping address", value: <span className="whitespace-pre-line">{customer.shipping_address ?? "—"}</span> },
                  { label: "Tax ID", value: customer.tax_id ?? "—" },
                  { label: "Registration no.", value: customer.registration_number ?? "—" },
                  { label: "Customer since", value: formatDate(customer.created_at) },
                  ...(customer.notes
                    ? [{ label: "Notes", value: <span className="whitespace-pre-line">{customer.notes}</span> }]
                    : []),
                ]}
              />
            </SummaryCard>
          }
        />
      </div>

      <CustomerFormDrawer open={editOpen} onOpenChange={setEditOpen} customer={customer} />
      <DeactivateCustomerDialog
        customers={[customer]}
        open={deactivateOpen}
        onOpenChange={setDeactivateOpen}
      />
    </>
  );
}
