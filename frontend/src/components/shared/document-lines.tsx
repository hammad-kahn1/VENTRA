import * as React from "react";

import { cn } from "@/lib/utils";

export interface DocumentColumn<T> {
  header: string;
  cell: (row: T) => React.ReactNode;
  align?: "right";
}

/** Read-only line items for a document shown in a detail panel. */
export function DocumentLines<T>({
  title = "Line items",
  rows,
  columns,
  rowKey,
  footer,
}: {
  title?: string;
  rows: T[];
  columns: DocumentColumn<T>[];
  rowKey: (row: T, index: number) => string;
  footer?: React.ReactNode;
}) {
  return (
    <section className="mt-6" aria-label={title}>
      <h3 className="mb-2 text-sm font-semibold">{title}</h3>
      <div className="overflow-x-auto rounded-lg border border-border">
        <table className="w-full min-w-[30rem] text-left text-sm">
          <thead className="bg-muted text-xs uppercase text-muted-foreground">
            <tr>
              {columns.map((column) => (
                <th key={column.header} scope="col" className={cn("px-3 py-2 font-medium", column.align === "right" && "text-right")}>
                  {column.header}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {rows.length === 0 ? (
              <tr>
                <td colSpan={columns.length} className="px-3 py-4 text-center text-muted-foreground">
                  No lines.
                </td>
              </tr>
            ) : (
              rows.map((row, index) => (
                <tr key={rowKey(row, index)}>
                  {columns.map((column) => (
                    <td key={column.header} className={cn("px-3 py-2", column.align === "right" && "text-right tabular-nums")}>
                      {column.cell(row)}
                    </td>
                  ))}
                </tr>
              ))
            )}
          </tbody>
          {footer ? <tfoot className="border-t border-border bg-muted/50">{footer}</tfoot> : null}
        </table>
      </div>
    </section>
  );
}
