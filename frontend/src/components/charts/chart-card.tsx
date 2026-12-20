"use client";

import { BarChart3, ChartColumn, Table2 } from "lucide-react";
import * as React from "react";

import { EmptyState } from "@/components/shared/empty-state";
import { ErrorState } from "@/components/shared/error-state";
import { ChartSkeleton } from "@/components/shared/skeletons";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

interface ChartCardProps {
  title: string;
  description?: string;
  height?: number;
  isLoading?: boolean;
  error?: unknown;
  onRetry?: () => void;
  isRetrying?: boolean;
  isEmpty?: boolean;
  emptyTitle?: string;
  emptyDescription?: string;
  /** Legend shown above the plot. */
  legend?: React.ReactNode;
  /** Table rendering of the same data; enables the chart/table toggle. */
  table?: React.ReactNode;
  className?: string;
  children: React.ReactNode;
}

/** Card frame for every chart: title, legend, loading/empty/error states and a table view. */
export function ChartCard({
  title,
  description,
  height = 280,
  isLoading,
  error,
  onRetry,
  isRetrying,
  isEmpty,
  emptyTitle = "No data for this period",
  emptyDescription = "Data will appear here once transactions are recorded.",
  legend,
  table,
  className,
  children,
}: ChartCardProps) {
  const [view, setView] = React.useState<"chart" | "table">("chart");
  const ready = !isLoading && !error && !isEmpty;

  return (
    <Card className={className}>
      <CardHeader>
        <div className="min-w-0">
          <CardTitle>{title}</CardTitle>
          {description ? <CardDescription>{description}</CardDescription> : null}
        </div>
        {ready && table ? (
          <Button
            variant="ghost"
            size="sm"
            onClick={() => setView((v) => (v === "chart" ? "table" : "chart"))}
            aria-pressed={view === "table"}
          >
            {view === "chart" ? <Table2 aria-hidden /> : <ChartColumn aria-hidden />}
            {view === "chart" ? "View as table" : "View as chart"}
          </Button>
        ) : null}
      </CardHeader>
      <CardContent>
        {isLoading ? (
          <ChartSkeleton height={height} />
        ) : error ? (
          <div style={{ minHeight: height }} className="flex items-center justify-center">
            <ErrorState error={error} onRetry={onRetry} retrying={isRetrying} compact />
          </div>
        ) : isEmpty ? (
          <div style={{ minHeight: height }} className="flex items-center justify-center">
            <EmptyState icon={BarChart3} title={emptyTitle} description={emptyDescription} compact />
          </div>
        ) : view === "table" && table ? (
          table
        ) : (
          <>
            {legend ? <div className="mb-4">{legend}</div> : null}
            <div style={{ height }} role="img" aria-label={`${title} chart. Use "View as table" for the values.`}>
              {children}
            </div>
          </>
        )}
      </CardContent>
    </Card>
  );
}
