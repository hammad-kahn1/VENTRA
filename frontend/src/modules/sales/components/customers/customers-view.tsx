"use client";

import { Ban, Eye, Pencil, Plus, UsersRound } from "lucide-react";
import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { EmptyState } from "@/components/shared/empty-state";
import { StatusBadge } from "@/components/shared/status-badge";
import { DataTable } from "@/components/tables/data-table";
import { RowActions } from "@/components/tables/row-actions";
import { dataTableColumnHelper } from "@/components/tables/table-features";
import { Button } from "@/components/ui/button";
import { formatDate } from "@/lib/utils";

import { useCustomerList } from "../../api";
import { useListState } from "../../hooks/use-list-state";
import type { Customer } from "../../types";
import { CustomerFormDrawer } from "./customer-form-drawer";
import { DeactivateCustomerDialog } from "./deactivate-customer-dialog";

const helper = dataTableColumnHelper<Customer>();

export function CustomersView() {
  const router = useRouter();
  const list = useListState({ searchable: true });
  const query = useCustomerList(list.params);
  const [editing, setEditing] = useState<Customer | null>(null);
  const [formOpen, setFormOpen] = useState(false);
  const [toDeactivate, setToDeactivate] = useState<Customer[]>([]);
  const [afterDeactivate, setAfterDeactivate] = useState<(() => void) | undefined>();

  function openForm(customer: Customer | null) {
    setEditing(customer);
    setFormOpen(true);
  }

  const columns = useMemo(
    () =>
      helper.columns([
        helper.accessor("name", {
          header: "Customer",
          enableHiding: false,
          cell: (info) => (
            <div>
              <p className="font-medium text-foreground">{info.getValue()}</p>
              {info.row.original.email ? (
                <p className="text-xs text-muted-foreground">{info.row.original.email}</p>
              ) : null}
            </div>
          ),
        }),
        helper.accessor("contact_person", { header: "Contact", cell: (info) => info.getValue() ?? "—" }),
        helper.accessor("phone", { header: "Phone", cell: (info) => info.getValue() ?? "—" }),
        helper.accessor("tax_id", { header: "Tax ID", cell: (info) => info.getValue() ?? "—" }),
        helper.accessor("is_active", {
          header: "Status",
          cell: (info) => <StatusBadge status={info.getValue() ? "Active" : "Inactive"} />,
        }),
        helper.accessor("created_at", { header: "Added", cell: (info) => formatDate(info.getValue()) }),
        helper.display({
          id: "actions",
          header: () => <span className="sr-only">Actions</span>,
          enableHiding: false,
          cell: (info) => {
            const customer = info.row.original;
            return (
              <RowActions
                label={customer.name}
                actions={[
                  { label: "View", icon: Eye, onSelect: () => router.push(`/sales/customers/${customer.id}`) },
                  { label: "Edit", icon: Pencil, onSelect: () => openForm(customer) },
                  {
                    label: "Deactivate",
                    icon: Ban,
                    destructive: true,
                    disabled: !customer.is_active,
                    onSelect: () => {
                      setAfterDeactivate(undefined);
                      setToDeactivate([customer]);
                    },
                  },
                ]}
              />
            );
          },
        }),
      ]),
    [router],
  );

  const addButton = (
    <Button onClick={() => openForm(null)}>
      <Plus aria-hidden />
      Add customer
    </Button>
  );

  return (
    <>
      <PageHeader
        title="Customers"
        description="Who you sell to. Open a customer to see their quotations, orders, invoices and balance."
        breadcrumbs={[{ label: "Home", href: "/dashboard" }, { label: "Sales", href: "/sales" }, { label: "Customers" }]}
        actions={addButton}
      />

      <DataTable
        label="Customers"
        columns={columns}
        data={query.data?.rows}
        isLoading={query.isPending}
        error={query.error}
        onRetry={() => void query.refetch()}
        isRetrying={query.isRefetching}
        searchPlaceholder="Search by name, contact or email…"
        filters={[
          {
            columnId: "active",
            label: "Statuses",
            options: [
              { value: "true", label: "Active" },
              { value: "false", label: "Inactive" },
            ],
          },
        ]}
        server={list.server(query.data, query.isPlaceholderData && query.isFetching)}
        getRowId={(customer) => customer.id}
        onRowClick={(customer) => router.push(`/sales/customers/${customer.id}`)}
        getRowLabel={(customer) => customer.name}
        bulkActions={(selected, clearSelection) => (
          <Button
            variant="outline"
            size="sm"
            className="text-danger hover:bg-danger-soft"
            disabled={!selected.some((customer) => customer.is_active)}
            onClick={() => {
              setAfterDeactivate(() => clearSelection);
              setToDeactivate(selected.filter((customer) => customer.is_active));
            }}
          >
            <Ban aria-hidden />
            Deactivate
          </Button>
        )}
        emptyState={
          <EmptyState
            icon={UsersRound}
            title="No customers yet"
            description="Add your first customer to start sending quotations."
            action={addButton}
          />
        }
      />

      <CustomerFormDrawer open={formOpen} onOpenChange={setFormOpen} customer={editing} />
      <DeactivateCustomerDialog
        customers={toDeactivate}
        open={toDeactivate.length > 0}
        onOpenChange={(open) => (open ? undefined : setToDeactivate([]))}
        onDone={afterDeactivate}
      />
    </>
  );
}
