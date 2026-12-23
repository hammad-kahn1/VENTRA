"use client";

import { FileQuestion } from "lucide-react";
import Link from "next/link";
import * as React from "react";

import { EmptyState } from "@/components/shared/empty-state";
import { ErrorState } from "@/components/shared/error-state";
import { TableSkeleton } from "@/components/shared/skeletons";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableFooter, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { ApiError, toNumber, type DecimalString } from "@/lib/api";
import { formatCurrency, formatNumber } from "@/lib/utils";

import { ProductName } from "./names";

export interface DocumentLine {
  line_number: number;
  product_id: string;
  quantity: DecimalString;
  unit_price: DecimalString;
  line_total: DecimalString;
  /** Invoices carry a snapshot of the product; quotations and orders only the id. */
  product_name?: string;
  sku?: string;
}

/** The line items of a quotation, order or invoice, with the document total. */
export function DocumentLines({ lines, total }: { lines: DocumentLine[]; total: DecimalString }) {
  return (
    <Card className="overflow-hidden">
      <CardHeader>
        <CardTitle>Line items</CardTitle>
      </CardHeader>
      <Table aria-label="Line items">
        <TableHeader>
          <TableRow className="hover:bg-transparent">
            <TableHead className="w-10">#</TableHead>
            <TableHead>Product</TableHead>
            <TableHead className="text-right">Qty</TableHead>
            <TableHead className="text-right">Unit price</TableHead>
            <TableHead className="text-right">Amount</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {lines.map((line) => (
            <TableRow key={line.line_number}>
              <TableCell className="text-muted-foreground">{line.line_number}</TableCell>
              <TableCell>
                {line.product_name ? (
                  <span>
                    <span className="font-medium text-foreground">{line.product_name}</span>
                    {line.sku ? <span className="ml-1.5 text-xs text-muted-foreground">{line.sku}</span> : null}
                  </span>
                ) : (
                  <ProductName id={line.product_id} />
                )}
              </TableCell>
              <TableCell className="text-right tabular-nums">{formatNumber(toNumber(line.quantity))}</TableCell>
              <TableCell className="text-right tabular-nums">{formatCurrency(toNumber(line.unit_price))}</TableCell>
              <TableCell className="text-right tabular-nums">{formatCurrency(toNumber(line.line_total))}</TableCell>
            </TableRow>
          ))}
        </TableBody>
        <TableFooter>
          <TableRow className="hover:bg-transparent">
            <TableCell colSpan={4} className="text-right font-medium">
              Total
            </TableCell>
            <TableCell className="text-right text-base font-semibold tabular-nums">
              {formatCurrency(toNumber(total))}
            </TableCell>
          </TableRow>
        </TableFooter>
      </Table>
    </Card>
  );
}

/** Two-column detail layout: the document on the left, a summary card on the right. */
export function DocumentLayout({ main, aside }: { main: React.ReactNode; aside: React.ReactNode }) {
  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_20rem]">
      <div className="min-w-0 space-y-6">{main}</div>
      <aside className="space-y-6">{aside}</aside>
    </div>
  );
}

export function SummaryCard({ title = "Summary", children }: { title?: string; children: React.ReactNode }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>{title}</CardTitle>
      </CardHeader>
      <CardContent>{children}</CardContent>
    </Card>
  );
}

export function DocumentSkeleton() {
  return (
    <div role="status" aria-label="Loading">
      <Skeleton className="h-4 w-48" />
      <Skeleton className="mt-4 h-8 w-72" />
      <div className="mt-8 grid gap-6 lg:grid-cols-[minmax(0,1fr)_20rem]">
        <Card className="overflow-hidden">
          <TableSkeleton rows={4} columns={5} />
        </Card>
        <Card className="space-y-3 p-6">
          {Array.from({ length: 5 }, (_, i) => (
            <Skeleton key={i} className="h-4 w-full" />
          ))}
        </Card>
      </div>
    </div>
  );
}

/** Not found gets its own message and a way back; other errors offer a retry. */
export function DocumentError({
  error,
  onRetry,
  retrying,
  backHref,
  backLabel,
}: {
  error: unknown;
  onRetry: () => void;
  retrying?: boolean;
  backHref: string;
  backLabel: string;
}) {
  if (error instanceof ApiError && error.status === 404) {
    return (
      <Card>
        <EmptyState
          icon={FileQuestion}
          title="We couldn't find that"
          description="It may have been removed, or the link may be wrong."
          action={
            <Button asChild variant="outline">
              <Link href={backHref}>{backLabel}</Link>
            </Button>
          }
        />
      </Card>
    );
  }
  return (
    <Card>
      <ErrorState error={error} onRetry={onRetry} retrying={retrying} />
    </Card>
  );
}
