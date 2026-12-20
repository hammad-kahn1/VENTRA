"use client";

import { Plus } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";

import { NewSalesOrderDialog } from "./new-sales-order-dialog";

export function SalesActions() {
  const [open, setOpen] = useState(false);
  return (
    <>
      <Button onClick={() => setOpen(true)}>
        <Plus aria-hidden />
        New sales order
      </Button>
      <NewSalesOrderDialog open={open} onOpenChange={setOpen} />
    </>
  );
}
