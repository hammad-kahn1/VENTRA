import { PackageCheck } from "lucide-react";
import Link from "next/link";

import { EmptyState } from "@/components/shared/empty-state";
import { ErrorState } from "@/components/shared/error-state";
import { StatusBadge } from "@/components/shared/status-badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { formatNumber } from "@/lib/utils";

import type { LowStockItem } from "../types";

interface LowStockCardProps {
  items: LowStockItem[] | undefined;
  isLoading: boolean;
  error: unknown;
  onRetry: () => void;
  isRetrying: boolean;
}

export function LowStockCard({ items, isLoading, error, onRetry, isRetrying }: LowStockCardProps) {
  return (
    <Card className="flex flex-col">
      <CardHeader>
        <div>
          <CardTitle>Low stock</CardTitle>
          <CardDescription>Items at or below their reorder point.</CardDescription>
        </div>
        <Button variant="ghost" size="sm" asChild>
          <Link href="/inventory">View inventory</Link>
        </Button>
      </CardHeader>
      <CardContent className="flex-1">
        {isLoading ? (
          <ul className="space-y-4" aria-label="Loading low stock items">
            {Array.from({ length: 4 }, (_, i) => (
              <li key={i} className="space-y-2">
                <Skeleton className="h-4 w-2/3" />
                <Skeleton className="h-2 w-full" />
              </li>
            ))}
          </ul>
        ) : error ? (
          <ErrorState error={error} onRetry={onRetry} retrying={isRetrying} compact />
        ) : !items?.length ? (
          <EmptyState
            compact
            icon={PackageCheck}
            title="Stock levels look healthy"
            description="Nothing is below its reorder point."
          />
        ) : (
          <ul className="space-y-4">
            {items.map((item) => {
              const ratio = Math.min(1, item.onHand / item.reorderPoint);
              return (
                <li key={item.sku}>
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium text-foreground">{item.name}</p>
                      <p className="text-xs text-muted-foreground">{item.sku}</p>
                    </div>
                    <StatusBadge status={item.onHand === 0 ? "Out of stock" : "Low stock"} />
                  </div>
                  <div className="mt-2 flex items-center gap-3">
                    <div
                      className="h-1.5 flex-1 overflow-hidden rounded-full bg-neutral-soft"
                      role="meter"
                      aria-label={`${item.name} stock level`}
                      aria-valuemin={0}
                      aria-valuemax={item.reorderPoint}
                      aria-valuenow={item.onHand}
                    >
                      <div
                        className={item.onHand === 0 ? "h-full bg-danger" : "h-full bg-accent"}
                        style={{ width: `${Math.max(ratio * 100, 2)}%` }}
                      />
                    </div>
                    <span className="w-20 text-right text-xs tabular-nums text-muted-foreground">
                      {formatNumber(item.onHand)} / {formatNumber(item.reorderPoint)}
                    </span>
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}
