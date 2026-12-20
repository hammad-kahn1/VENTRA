"use client";

import {
  flexRender,
  useTable,
  type ColumnFiltersState,
  type PaginationState,
  type RowData,
  type SortingState,
} from "@tanstack/react-table";
import { ArrowDown, ArrowUp, ArrowUpDown, Search, SearchX, X } from "lucide-react";
import * as React from "react";

import { Pagination } from "@/components/navigation/pagination";
import { EmptyState } from "@/components/shared/empty-state";
import { ErrorState } from "@/components/shared/error-state";
import { TableSkeleton } from "@/components/shared/skeletons";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { cn } from "@/lib/utils";

import { dataTableFeatures, type DataTableColumn } from "./table-features";

const ALL = "__all__";

export interface DataTableFilter {
  columnId: string;
  label: string;
  options: { label: string; value: string }[];
}

interface DataTableProps<TData extends RowData> {
  /** Keep stable (module scope or useMemo) so row models are not rebuilt each render. */
  columns: DataTableColumn<TData>[];
  data: TData[] | undefined;
  /** Accessible table name. */
  label: string;
  isLoading?: boolean;
  error?: unknown;
  onRetry?: () => void;
  isRetrying?: boolean;
  searchPlaceholder?: string;
  filters?: DataTableFilter[];
  /** Shown when there is no data at all (not when filters hide everything). */
  emptyState?: React.ReactNode;
  /** Opens a record; rows become keyboard-activatable. */
  onRowClick?: (row: TData) => void;
  getRowLabel?: (row: TData) => string;
  /** Extra controls on the right of the toolbar, e.g. an Export button. */
  toolbarActions?: React.ReactNode;
  initialSorting?: SortingState;
  pageSize?: number;
}

const NO_ROWS: never[] = [];

export function DataTable<TData extends RowData>({
  columns,
  data,
  label,
  isLoading = false,
  error,
  onRetry,
  isRetrying,
  searchPlaceholder = "Search…",
  filters = [],
  emptyState,
  onRowClick,
  getRowLabel,
  toolbarActions,
  initialSorting = [],
  pageSize = 10,
}: DataTableProps<TData>) {
  const [sorting, setSorting] = React.useState<SortingState>(initialSorting);
  const [columnFilters, setColumnFilters] = React.useState<ColumnFiltersState>([]);
  const [globalFilter, setGlobalFilter] = React.useState("");
  const [pagination, setPagination] = React.useState<PaginationState>({ pageIndex: 0, pageSize });

  const rows = (data ?? NO_ROWS) as TData[];

  const table = useTable({
    features: dataTableFeatures,
    data: rows,
    columns,
    globalFilterFn: "includesString",
    state: { sorting, columnFilters, globalFilter, pagination },
    onSortingChange: setSorting,
    onColumnFiltersChange: setColumnFilters,
    onGlobalFilterChange: setGlobalFilter,
    onPaginationChange: setPagination,
    autoResetPageIndex: true,
  });

  const filtered = globalFilter !== "" || columnFilters.length > 0;
  const filteredCount = table.getFilteredRowModel().rows.length;

  function clearFilters() {
    setGlobalFilter("");
    setColumnFilters([]);
  }

  let body: React.ReactNode;
  if (isLoading) {
    body = <TableSkeleton columns={Math.min(columns.length, 6)} />;
  } else if (error) {
    body = <ErrorState error={error} onRetry={onRetry} retrying={isRetrying} compact />;
  } else if (rows.length === 0) {
    body = emptyState ?? <EmptyState title="Nothing here yet" compact />;
  } else {
    body = (
      <>
        <Table aria-label={label}>
          <TableHeader>
            {table.getHeaderGroups().map((headerGroup) => (
              <TableRow key={headerGroup.id} className="hover:bg-transparent">
                {headerGroup.headers.map((header) => {
                  const sortable = header.column.getCanSort();
                  const sorted = header.column.getIsSorted();
                  const content = header.isPlaceholder
                    ? null
                    : flexRender(header.column.columnDef.header, header.getContext());
                  return (
                    <TableHead
                      key={header.id}
                      aria-sort={
                        sorted === "asc" ? "ascending" : sorted === "desc" ? "descending" : undefined
                      }
                      className={cn(header.column.columnDef.meta?.align === "right" && "text-right")}
                    >
                      {sortable ? (
                        <button
                          type="button"
                          onClick={header.column.getToggleSortingHandler()}
                          className={cn(
                            "-mx-1.5 inline-flex items-center gap-1 rounded px-1.5 py-1 uppercase transition-colors hover:text-foreground",
                            sorted && "text-foreground",
                          )}
                        >
                          {content}
                          {sorted === "asc" ? (
                            <ArrowUp className="size-3.5" aria-hidden />
                          ) : sorted === "desc" ? (
                            <ArrowDown className="size-3.5" aria-hidden />
                          ) : (
                            <ArrowUpDown className="size-3.5 opacity-50" aria-hidden />
                          )}
                        </button>
                      ) : (
                        content
                      )}
                    </TableHead>
                  );
                })}
              </TableRow>
            ))}
          </TableHeader>
          <TableBody>
            {filteredCount === 0 ? (
              <TableRow className="hover:bg-transparent">
                <TableCell colSpan={columns.length} className="p-0">
                  <EmptyState
                    compact
                    icon={SearchX}
                    title="No matching results"
                    description="Try a different search term or clear the filters."
                    action={
                      <Button variant="outline" size="sm" onClick={clearFilters}>
                        Clear filters
                      </Button>
                    }
                  />
                </TableCell>
              </TableRow>
            ) : (
              table.getRowModel().rows.map((row) => (
                <TableRow
                  key={row.id}
                  tabIndex={onRowClick ? 0 : undefined}
                  aria-label={onRowClick && getRowLabel ? `Open ${getRowLabel(row.original)}` : undefined}
                  onClick={onRowClick ? () => onRowClick(row.original) : undefined}
                  onKeyDown={
                    onRowClick
                      ? (event) => {
                          if (event.key === "Enter" || event.key === " ") {
                            event.preventDefault();
                            onRowClick(row.original);
                          }
                        }
                      : undefined
                  }
                  className={cn(
                    onRowClick &&
                      "cursor-pointer focus-visible:bg-highlight/60 focus-visible:outline-2 focus-visible:-outline-offset-2",
                  )}
                >
                  {row.getAllCells().map((cell) => (
                    <TableCell
                      key={cell.id}
                      className={cn(cell.column.columnDef.meta?.align === "right" && "text-right tabular-nums")}
                    >
                      {flexRender(cell.column.columnDef.cell, cell.getContext())}
                    </TableCell>
                  ))}
                </TableRow>
              ))
            )}
          </TableBody>
        </Table>
        {filteredCount > 0 ? (
          <div className="border-t border-border">
            <Pagination
              pageIndex={pagination.pageIndex}
              pageSize={pagination.pageSize}
              totalItems={filteredCount}
              onPageChange={(pageIndex) => setPagination((p) => ({ ...p, pageIndex }))}
              onPageSizeChange={(size) => setPagination({ pageIndex: 0, pageSize: size })}
            />
          </div>
        ) : null}
      </>
    );
  }

  const showToolbar = !error && (isLoading || rows.length > 0);

  return (
    <Card className="overflow-hidden">
      {showToolbar ? (
        <div className="flex flex-col gap-3 border-b border-border p-4 md:flex-row md:items-center">
          <div className="relative w-full md:max-w-xs">
            <Search
              className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground"
              aria-hidden
            />
            <Input
              type="search"
              value={globalFilter}
              onChange={(event) => setGlobalFilter(event.target.value)}
              placeholder={searchPlaceholder}
              aria-label={`Search ${label.toLowerCase()}`}
              className="pl-9"
              disabled={isLoading}
            />
          </div>
          <div className="flex flex-1 flex-wrap items-center gap-2">
            {filters.map((filter) => {
              const value = (table.getColumn(filter.columnId)?.getFilterValue() as string) ?? ALL;
              return (
                <Select
                  key={filter.columnId}
                  value={value}
                  disabled={isLoading}
                  onValueChange={(next) =>
                    table.getColumn(filter.columnId)?.setFilterValue(next === ALL ? undefined : next)
                  }
                >
                  <SelectTrigger className="w-auto min-w-36" aria-label={`Filter by ${filter.label.toLowerCase()}`}>
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value={ALL}>All {filter.label.toLowerCase()}</SelectItem>
                    {filter.options.map((option) => (
                      <SelectItem key={option.value} value={option.value}>
                        {option.label}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              );
            })}
            {filtered ? (
              <Button variant="ghost" size="sm" onClick={clearFilters}>
                <X aria-hidden />
                Reset
              </Button>
            ) : null}
          </div>
          {toolbarActions ? <div className="flex items-center gap-2">{toolbarActions}</div> : null}
        </div>
      ) : null}
      {body}
    </Card>
  );
}
