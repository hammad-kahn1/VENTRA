import type { Metadata } from "next";

import { PageHeader } from "@/components/layout/page-header";
import { OrdersTable } from "@/modules/sales/components/orders/orders-table";

export const metadata: Metadata = { title: "Sales orders" };

export default function OrdersPage() {
  return (
    <>
      <PageHeader
        title="Sales orders"
        description="Created from accepted quotations. Confirm, fulfil, then invoice."
        breadcrumbs={[{ label: "Home", href: "/dashboard" }, { label: "Sales", href: "/sales" }, { label: "Sales orders" }]}
      />
      <OrdersTable />
    </>
  );
}
