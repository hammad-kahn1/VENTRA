import { ArrowDownRight, ArrowUpRight, Minus, type LucideIcon } from "lucide-react";

import { Card } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { cn, formatPercent } from "@/lib/utils";

interface StatCardProps {
  label: string;
  value: string;
  icon?: LucideIcon;
  /** Relative change versus the comparison period, e.g. 0.124 for +12.4%. */
  change?: number;
  /** Text after the change, e.g. "vs last month". */
  changeLabel?: string;
  /** Set when a decrease is good news (costs, overdue amounts). */
  invertTrend?: boolean;
  /** A short supporting line shown when there is no trend. */
  hint?: string;
  className?: string;
}

export function StatCard({
  label,
  value,
  icon: Icon,
  change,
  changeLabel = "vs last month",
  invertTrend = false,
  hint,
  className,
}: StatCardProps) {
  const direction = change === undefined || change === 0 ? "flat" : change > 0 ? "up" : "down";
  const good = direction === "flat" ? null : (direction === "up") !== invertTrend;
  const TrendIcon = direction === "up" ? ArrowUpRight : direction === "down" ? ArrowDownRight : Minus;

  return (
    <Card className={cn("p-5", className)}>
      <div className="flex items-start justify-between gap-3">
        <p className="text-sm font-medium text-muted-foreground">{label}</p>
        {Icon ? (
          <span className="flex size-9 items-center justify-center rounded-md bg-secondary text-primary">
            <Icon className="size-[18px]" aria-hidden />
          </span>
        ) : null}
      </div>
      <p className="mt-2 text-2xl font-semibold tracking-tight text-foreground tabular-nums">{value}</p>
      {change !== undefined ? (
        <p className="mt-2 flex flex-wrap items-center gap-1.5 text-xs text-muted-foreground">
          <span
            className={cn(
              "inline-flex items-center gap-0.5 rounded-full px-1.5 py-0.5 font-medium",
              good === null && "bg-neutral-soft text-neutral",
              good === true && "bg-success-soft text-success",
              good === false && "bg-danger-soft text-danger",
            )}
          >
            <TrendIcon className="size-3.5" aria-hidden />
            <span className="sr-only">{direction === "up" ? "Up" : direction === "down" ? "Down" : "No change"}</span>
            {formatPercent(Math.abs(change))}
          </span>
          {changeLabel}
        </p>
      ) : hint ? (
        <p className="mt-2 text-xs text-muted-foreground">{hint}</p>
      ) : null}
    </Card>
  );
}

export function StatCardSkeleton() {
  return (
    <Card className="p-5">
      <div className="flex items-start justify-between">
        <Skeleton className="h-4 w-24" />
        <Skeleton className="size-9" />
      </div>
      <Skeleton className="mt-3 h-7 w-32" />
      <Skeleton className="mt-3 h-4 w-28" />
    </Card>
  );
}
