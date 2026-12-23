"use client";

import { useState } from "react";

import type { DataTableServerState } from "@/components/tables/data-table";
import { useDebouncedValue } from "@/hooks/use-debounced-value";
import type { Page } from "@/lib/api";

import type { ListParams } from "../api";

/**
 * Page, search and filter state for a server-paged list.
 * Changing the search or a filter returns to the first page.
 */
export function useListState({ searchable = false, pageSize: initialPageSize = 20 } = {}) {
  const [pageIndex, setPageIndex] = useState(0);
  const [pageSize, setPageSize] = useState(initialPageSize);
  const [search, setSearch] = useState("");
  const [filterValues, setFilterValues] = useState<Record<string, string | undefined>>({});
  const debouncedSearch = useDebouncedValue(search, 300);

  const params: ListParams = {
    pageIndex,
    pageSize,
    search: searchable ? debouncedSearch : undefined,
    status: filterValues.status,
    isActive: filterValues.active === undefined ? undefined : filterValues.active === "true",
  };

  function server(page: Page<unknown> | undefined, isFetching: boolean): DataTableServerState {
    return {
      pageIndex,
      pageSize,
      hasNextPage: page?.hasNextPage ?? false,
      onPageChange: setPageIndex,
      onPageSizeChange: (size) => {
        setPageSize(size);
        setPageIndex(0);
      },
      search: searchable ? search : undefined,
      onSearchChange: searchable
        ? (value) => {
            setSearch(value);
            setPageIndex(0);
          }
        : undefined,
      filterValues,
      onFilterChange: (columnId, value) => {
        setFilterValues((current) => ({ ...current, [columnId]: value }));
        setPageIndex(0);
      },
      isFetching,
    };
  }

  return { params, server };
}
