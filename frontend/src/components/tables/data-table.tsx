"use client";

import {
  flexRender,
  useTable,
  type ColumnFiltersState,
  type PaginationState,
  type RowData,
  type RowSelectionState,
  type SortingState,
  type ColumnVisibilityState,
} from "@tanstack/react-table";
import { ArrowDown, ArrowUp, ArrowUpDown, Columns3, Search, SearchX, X } from "lucide-react";
import * as React from "react";

import { Pagination } from "@/components/navigation/pagination";
import { EmptyState } from "@/components/shared/empty-state";
import { ErrorState } from "@/components/shared/error-state";
import { TableSkeleton } from "@/components/shared/skeletons";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import {
  DropdownMenu,
  DropdownMenuCheckboxItem,
  DropdownMenuContent,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { cn } from "@/lib/utils";

import { dataTableFeatures, type DataTableColumn } from "./table-features";

const ALL = "__all__";
const SELECT_COLUMN_ID = "_select";

export interface DataTableFilter {
  columnId: string;
  label: string;
  options: { label: string; value: string }[];
}

/**
 * Server mode: the API does the searching, filtering and paging, and the table only
 * renders the current page. Sorting is off, because sorting one page would mislead.
 */
export interface DataTableServerState {
  pageIndex: number;
  pageSize: number;
  hasNextPage: boolean;
  onPageChange: (pageIndex: number) => void;
  onPageSizeChange: (pageSize: number) => void;
  /** Omit `onSearchChange` when the endpoint has no search parameter: the box is hidden. */
  search?: string;
  onSearchChange?: (search: string) => void;
  /** Current filter values, keyed by `DataTableFilter.columnId`. */
  filterValues?: Record<string, string | undefined>;
  onFilterChange?: (columnId: string, value: string | undefined) => void;
  /** True while a later page or filter loads; the current rows stay visible but dimmed. */
  isFetching?: boolean;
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
  /** Stable row ids keep the selection correct; defaults to the row index. */
  getRowId?: (row: TData) => string;
  /** Extra controls on the right of the toolbar, e.g. an Export button. */
  toolbarActions?: React.ReactNode;
  /** Enables row checkboxes; renders the actions for the selected rows. */
  bulkActions?: (selected: TData[], clearSelection: () => void) => React.ReactNode;
  /** Shows the "Columns" menu for hiding columns. On by default. */
  enableColumnVisibility?: boolean;
  initialSorting?: SortingState;
  pageSize?: number;
  server?: DataTableServerState;
}

const NO_ROWS: never[] = [];

function columnLabel(header: unknown, id: string): string {
  return typeof header === "string" ? header : id.replace(/_/g, " ");
}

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
  getRowId,
  toolbarActions,
  bulkActions,
  enableColumnVisibility = true,
  initialSorting = [],
  pageSize = 10,
  server,
}: DataTableProps<TData>) {
  const [sorting, setSorting] = React.useState<SortingState>(initialSorting);
  const [columnFilters, setColumnFilters] = React.useState<ColumnFiltersState>([]);
  const [globalFilter, setGlobalFilter] = React.useState("");
  const [pagination, setPagination] = React.useState<PaginationState>({ pageIndex: 0, pageSize });
  const [columnVisibility, setColumnVisibility] = React.useState<ColumnVisibilityState>({});
  const [rowSelection, setRowSelection] = React.useState<RowSelectionState>({});

  const rows = (data ?? NO_ROWS) as TData[];
  const selectable = bulkActions !== undefined;

  const allColumns = React.useMemo<DataTableColumn<TData>[]>(() => {
    if (!selectable) return columns;
    const selectColumn: DataTableColumn<TData> = {
      id: SELECT_COLUMN_ID,
      enableSorting: false,
      enableHiding: false,
      header: ({ table }) => (
        <Checkbox
          aria-label="Select all rows on this page"
          checked={table.getIsAllPageRowsSelected()}
          indeterminate={table.getIsSomePageRowsSelected()}
          onChange={table.getToggleAllPageRowsSelectedHandler()}
        />
      ),
      cell: ({ row }) => (
        <Checkbox
          aria-label={getRowLabel ? `Select ${getRowLabel(row.original)}` : "Select row"}
          checked={row.getIsSelected()}
          onChange={row.getToggleSelectedHandler()}
          onClick={(event) => event.stopPropagation()}
          onKeyDown={(event) => event.stopPropagation()}
        />
      ),
    };
    return [selectColumn, ...columns];
    // getRowLabel only shapes an aria-label; callers usually pass an inline function.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [columns, selectable]);

  const table = useTable({
    features: dataTableFeatures,
    data: rows,
    columns: allColumns,
    getRowId: getRowId ? (row: TData) => getRowId(row) : undefined,
    globalFilterFn: "includesString",
    state: server
      ? { columnVisibility, rowSelection }
      : { sorting, columnFilters, globalFilter, pagination, columnVisibility, rowSelection },
    manualPagination: Boolean(server),
    manualFiltering: Boolean(server),
    manualSorting: Boolean(server),
    enableSorting: !server,
    onSortingChange: setSorting,
    onColumnFiltersChange: setColumnFilters,
    onGlobalFilterChange: setGlobalFilter,
    onPaginationChange: setPagination,
    onColumnVisibilityChange: setColumnVisibility,
    onRowSelectionChange: setRowSelection,
    autoResetPageIndex: !server,
  });

  const clearSelection = () => setRowSelection({});
  const serverSearch = server?.search ?? "";
  const serverFiltered =
    serverSearch.trim() !== "" || Object.values(server?.filterValues ?? {}).some((value) => value !== undefined);
  const filtered = server ? serverFiltered : globalFilter !== "" || columnFilters.length > 0;
  const visibleCount = server ? rows.length : table.getFilteredRowModel().rows.length;
  const selectedRows = selectable ? table.getSelectedRowModel().rows.map((row) => row.original) : [];
  const visibleColumnCount = table.getVisibleLeafColumns().length;
  const hideableColumns = table.getAllLeafColumns().filter((column) => column.getCanHide());

  function clearFilters() {
    clearSelection();
    if (server) {
      server.onSearchChange?.("");
      for (const filter of filters) server.onFilterChange?.(filter.columnId, undefined);
      return;
    }
    setGlobalFilter("");
    setColumnFilters([]);
  }

  function changePage(pageIndex: number) {
    clearSelection();
    if (server) server.onPageChange(pageIndex);
    else setPagination((p) => ({ ...p, pageIndex }));
  }

  function changePageSize(size: number) {
    clearSelection();
    if (server) server.onPageSizeChange(size);
    else setPagination({ pageIndex: 0, pageSize: size });
  }

  const noMatches = (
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
  );

  let body: React.ReactNode;
  if (isLoading) {
    body = <TableSkeleton columns={Math.min(allColumns.length, 6)} />;
  } else if (error) {
    body = <ErrorState error={error} onRetry={onRetry} retrying={isRetrying} compact />;
  } else if (rows.length === 0 && !(server && filtered)) {
    body = emptyState ?? <EmptyState title="Nothing here yet" compact />;
  } else {
    body = (
      <>
        <div
          aria-busy={server?.isFetching || undefined}
          className={cn("transition-opacity", server?.isFetching && "opacity-60")}
        >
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
                        className={cn(
                          header.column.columnDef.meta?.align === "right" && "text-right",
                          header.column.id === SELECT_COLUMN_ID && "w-10",
                        )}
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
              {visibleCount === 0 ? (
                <TableRow className="hover:bg-transparent">
                  <TableCell colSpan={visibleColumnCount} className="p-0">
                    {noMatches}
                  </TableCell>
                </TableRow>
              ) : (
                table.getRowModel().rows.map((row) => (
                  <TableRow
                    key={row.id}
                    data-state={row.getIsSelected() ? "selected" : undefined}
                    tabIndex={onRowClick ? 0 : undefined}
                    aria-label={onRowClick && getRowLabel ? `Open ${getRowLabel(row.original)}` : undefined}
                    onClick={onRowClick ? () => onRowClick(row.original) : undefined}
                    onKeyDown={
                      onRowClick
                        ? (event) => {
                            if (event.target !== event.currentTarget) return;
                            if (event.key === "Enter" || event.key === " ") {
                              event.preventDefault();
                              onRowClick(row.original);
                            }
                          }
                        : undefined
                    }
                    className={cn(
                      row.getIsSelected() && "bg-highlight/40",
                      onRowClick &&
                        "cursor-pointer focus-visible:bg-highlight/60 focus-visible:outline-2 focus-visible:-outline-offset-2",
                    )}
                  >
                    {row.getVisibleCells().map((cell) => (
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
        </div>
        {server ? (
          <div className="border-t border-border">
            <Pagination
              pageIndex={server.pageIndex}
              pageSize={server.pageSize}
              hasNextPage={server.hasNextPage}
              pageItemCount={rows.length}
              onPageChange={changePage}
              onPageSizeChange={changePageSize}
              disabled={server.isFetching}
            />
          </div>
        ) : visibleCount > 0 ? (
          <div className="border-t border-border">
            <Pagination
              pageIndex={pagination.pageIndex}
              pageSize={pagination.pageSize}
              totalItems={visibleCount}
              onPageChange={changePage}
              onPageSizeChange={changePageSize}
            />
          </div>
        ) : null}
      </>
    );
  }

  const showToolbar = !error && (isLoading || rows.length > 0 || (server !== undefined && filtered));
  const showSearch = server ? server.onSearchChange !== undefined : true;

  return (
    <Card className="overflow-hidden">
      {showToolbar ? (
        <div className="flex flex-col gap-3 border-b border-border p-4 md:flex-row md:items-center">
          {showSearch ? (
            <div className="relative w-full md:max-w-xs">
              <Search
                className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground"
                aria-hidden
              />
              <Input
                type="search"
                value={server ? serverSearch : globalFilter}
                onChange={(event) => {
                  clearSelection();
                  if (server) server.onSearchChange?.(event.target.value);
                  else setGlobalFilter(event.target.value);
                }}
                placeholder={searchPlaceholder}
                aria-label={`Search ${label.toLowerCase()}`}
                className="pl-9"
                disabled={isLoading}
              />
            </div>
          ) : null}
          <div className="flex flex-1 flex-wrap items-center gap-2">
            {filters.map((filter) => {
              const value =
                (server
                  ? server.filterValues?.[filter.columnId]
                  : (table.getColumn(filter.columnId)?.getFilterValue() as string | undefined)) ?? ALL;
              return (
                <Select
                  key={filter.columnId}
                  value={value}
                  disabled={isLoading}
                  onValueChange={(next) => {
                    clearSelection();
                    const resolved = next === ALL ? undefined : next;
                    if (server) server.onFilterChange?.(filter.columnId, resolved);
                    else table.getColumn(filter.columnId)?.setFilterValue(resolved);
                  }}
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
          <div className="flex items-center gap-2">
            {toolbarActions}
            {enableColumnVisibility && hideableColumns.length > 1 ? (
              <DropdownMenu>
                <DropdownMenuTrigger asChild>
                  <Button variant="outline" size="sm" disabled={isLoading}>
                    <Columns3 aria-hidden />
                    Columns
                  </Button>
                </DropdownMenuTrigger>
                <DropdownMenuContent>
                  <DropdownMenuLabel className="text-xs font-medium text-muted-foreground">
                    Show columns
                  </DropdownMenuLabel>
                  <DropdownMenuSeparator />
                  {hideableColumns.map((column) => (
                    <DropdownMenuCheckboxItem
                      key={column.id}
                      checked={column.getIsVisible()}
                      // Keep the menu open so several columns can be toggled in a row.
                      onSelect={(event) => event.preventDefault()}
                      onCheckedChange={(checked) => column.toggleVisibility(Boolean(checked))}
                    >
                      {columnLabel(column.columnDef.header, column.id)}
                    </DropdownMenuCheckboxItem>
                  ))}
                </DropdownMenuContent>
              </DropdownMenu>
            ) : null}
          </div>
        </div>
      ) : null}
      {selectable && selectedRows.length > 0 ? (
        <div
          role="region"
          aria-label="Bulk actions"
          className="flex flex-wrap items-center gap-2 border-b border-border bg-secondary/60 px-4 py-2.5 text-sm"
        >
          <span className="font-medium text-foreground">{selectedRows.length} selected</span>
          <div className="flex flex-wrap items-center gap-2">{bulkActions?.(selectedRows, clearSelection)}</div>
          <Button variant="ghost" size="sm" className="ml-auto" onClick={clearSelection}>
            Clear selection
          </Button>
        </div>
      ) : null}
      {body}
    </Card>
  );
}
