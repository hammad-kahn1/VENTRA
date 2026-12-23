"use client";

import { useId } from "react";
import { ChevronLeft, ChevronRight, ChevronsLeft, ChevronsRight } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { formatNumber } from "@/lib/utils";

interface PaginationProps {
  /** Zero-based page index. */
  pageIndex: number;
  pageSize: number;
  /**
   * Total rows across all pages. Leave undefined when the server doesn't report a total:
   * the control then shows Previous/Next only, driven by `hasNextPage`.
   */
  totalItems?: number;
  /** Used when `totalItems` is undefined. */
  hasNextPage?: boolean;
  /** Rows on the current page, used for the "Showing" range when the total is unknown. */
  pageItemCount?: number;
  onPageChange: (pageIndex: number) => void;
  onPageSizeChange?: (pageSize: number) => void;
  pageSizeOptions?: number[];
  /** Disables the buttons, e.g. while the next page loads. */
  disabled?: boolean;
}

export function Pagination({
  pageIndex,
  pageSize,
  totalItems,
  hasNextPage = false,
  pageItemCount = 0,
  onPageChange,
  onPageSizeChange,
  pageSizeOptions = [10, 20, 50],
  disabled = false,
}: PaginationProps) {
  const labelId = useId();
  const sizes = [...new Set([...pageSizeOptions, pageSize])].sort((a, b) => a - b);
  const known = totalItems !== undefined;
  const pageCount = known ? Math.max(1, Math.ceil(totalItems / pageSize)) : undefined;
  const itemsOnPage = known ? Math.max(0, Math.min(pageSize, totalItems - pageIndex * pageSize)) : pageItemCount;
  const first = itemsOnPage === 0 ? 0 : pageIndex * pageSize + 1;
  const last = pageIndex * pageSize + itemsOnPage;
  const canPrev = pageIndex > 0 && !disabled;
  const canNext = (known ? pageIndex < (pageCount ?? 1) - 1 : hasNextPage) && !disabled;

  return (
    <nav
      aria-label="Pagination"
      className="flex flex-col gap-3 px-4 py-3 text-sm text-muted-foreground sm:flex-row sm:items-center sm:justify-between"
    >
      <p aria-live="polite">
        Showing <span className="font-medium text-foreground">{formatNumber(first)}</span>–
        <span className="font-medium text-foreground">{formatNumber(last)}</span>
        {known ? (
          <>
            {" "}
            of <span className="font-medium text-foreground">{formatNumber(totalItems)}</span>
          </>
        ) : null}
      </p>
      <div className="flex flex-wrap items-center gap-3">
        {onPageSizeChange ? (
          <div className="flex items-center gap-2">
            <span id={labelId}>Rows</span>
            <Select value={String(pageSize)} onValueChange={(value) => onPageSizeChange(Number(value))}>
              <SelectTrigger className="h-8 w-[4.5rem]" aria-labelledby={labelId}>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {sizes.map((size) => (
                  <SelectItem key={size} value={String(size)}>
                    {size}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
        ) : null}
        <span>{known ? `Page ${pageIndex + 1} of ${pageCount}` : `Page ${pageIndex + 1}`}</span>
        <div className="flex items-center gap-1">
          {known ? (
            <Button variant="outline" size="icon-sm" aria-label="First page" disabled={!canPrev} onClick={() => onPageChange(0)}>
              <ChevronsLeft aria-hidden />
            </Button>
          ) : null}
          <Button variant="outline" size="icon-sm" aria-label="Previous page" disabled={!canPrev} onClick={() => onPageChange(pageIndex - 1)}>
            <ChevronLeft aria-hidden />
          </Button>
          <Button variant="outline" size="icon-sm" aria-label="Next page" disabled={!canNext} onClick={() => onPageChange(pageIndex + 1)}>
            <ChevronRight aria-hidden />
          </Button>
          {known ? (
            <Button
              variant="outline"
              size="icon-sm"
              aria-label="Last page"
              disabled={!canNext}
              onClick={() => onPageChange((pageCount ?? 1) - 1)}
            >
              <ChevronsRight aria-hidden />
            </Button>
          ) : null}
        </div>
      </div>
    </nav>
  );
}
