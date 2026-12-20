import type { Metadata } from "next";

import { OrderDetail } from "@/modules/sales/components/orders/order-detail";

export const metadata: Metadata = { title: "Sales order" };

export default async function OrderPage(props: PageProps<"/sales/orders/[id]">) {
  const { id } = await props.params;
  return <OrderDetail id={id} />;
}
