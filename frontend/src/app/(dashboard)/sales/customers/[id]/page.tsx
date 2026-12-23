import type { Metadata } from "next";

import { CustomerDetail } from "@/modules/sales/components/customers/customer-detail";

export const metadata: Metadata = { title: "Customer" };

export default async function CustomerPage(props: PageProps<"/sales/customers/[id]">) {
  const { id } = await props.params;
  return <CustomerDetail id={id} />;
}
