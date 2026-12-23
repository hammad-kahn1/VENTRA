"use client";

import { useInfiniteQuery } from "@tanstack/react-query";
import { Download, History } from "lucide-react";
import { useMemo } from "react";

import { EmptyState } from "@/components/shared/empty-state";
import { RequirePermission } from "@/components/shared/require-permission";
import { DataTable } from "@/components/tables/data-table";
import { dataTableColumnHelper } from "@/components/tables/table-features";
import { Button } from "@/components/ui/button";
import { apiFetch } from "@/lib/api/client";
import { useUsers } from "@/lib/api/resources";
import type { AuditLogEntry } from "@/lib/api/types";
import { downloadCsv, formatDateTime, humanize } from "@/lib/utils";

const PAGE = 100;

type AuditRow = AuditLogEntry & { actor: string; event: string; details: string };

/** The audit writer only stores allow-listed metadata, so it is safe to show as-is. */
function describe(metadata: Record<string, unknown>) {
  return Object.entries(metadata)
    .map(([key, value]) => `${humanize(key)}: ${Array.isArray(value) ? value.map(String).map(humanize).join(", ") : String(value)}`)
    .join(" · ");
}

const helper = dataTableColumnHelper<AuditRow>();
const columns = helper.columns([
  helper.accessor("occurred_at", { header: "When", cell: (info) => formatDateTime(info.getValue()) }),
  helper.accessor("actor", { header: "Who" }),
  helper.accessor("event", { header: "Event", cell: (info) => <span className="font-medium text-foreground">{info.getValue()}</span> }),
  helper.accessor((row) => humanize(row.entity_type), { id: "entity_type", header: "Record type", filterFn: "equalsString" }),
  helper.accessor("details", { header: "Details", cell: (info) => <span className="text-xs text-muted-foreground">{info.getValue() || "—"}</span> }),
]);

export function AuditLog() {
  const users = useUsers();
  const query = useInfiniteQuery({
    queryKey: ["audit-logs", "all"],
    initialPageParam: 0,
    queryFn: ({ pageParam }) => apiFetch<AuditLogEntry[]>("audit-logs", { cache: "no-store", query: { limit: PAGE, offset: pageParam } }),
    getNextPageParam: (last, pages) => (last.length === PAGE ? pages.length * PAGE : undefined),
  });
  const names = useMemo(() => new Map((users.data ?? []).map((row) => [row.id, row.full_name || row.email])), [users.data]);
  const rows = useMemo<AuditRow[]>(
    () =>
      (query.data?.pages.flat() ?? []).map((entry) => {
        const [entity, verb = ""] = entry.action.split(".");
        return {
          ...entry,
          actor: entry.actor_id ? names.get(entry.actor_id) ?? "Unknown user" : "System",
          event: humanize(`${entity}_${verb}`),
          details: describe(entry.metadata ?? {}),
        };
      }),
    [query.data, names],
  );
  const entityTypes = [...new Set(rows.map((row) => humanize(row.entity_type)))].sort();

  return (
    <RequirePermission any={["audit_logs:read"]}>
      <p className="mb-4 text-sm text-muted-foreground">
        An append-only record of sign-ins, setting changes and business transactions. Entries cannot be edited or deleted.
      </p>
      <DataTable
        label="Audit log"
        columns={columns}
        data={rows}
        isLoading={query.isPending}
        error={query.error}
        onRetry={() => void query.refetch()}
        searchPlaceholder="Search events, people or details…"
        filters={[{ columnId: "entity_type", label: "Record type", options: entityTypes.map((value) => ({ value, label: value })) }]}
        initialSorting={[{ id: "occurred_at", desc: true }]}
        toolbarActions={
          <>
            {query.hasNextPage ? (
              <Button variant="outline" size="sm" loading={query.isFetchingNextPage} onClick={() => void query.fetchNextPage()}>
                Load older entries
              </Button>
            ) : null}
            <Button variant="outline" size="sm" disabled={!rows.length} onClick={() => downloadCsv("audit-log", [
              { header: "When", value: (row: AuditRow) => row.occurred_at },
              { header: "Who", value: (row) => row.actor },
              { header: "Action", value: (row) => row.action },
              { header: "Record type", value: (row) => row.entity_type },
              { header: "Record ID", value: (row) => row.entity_id },
              { header: "Details", value: (row) => row.details },
            ], rows)}><Download aria-hidden /> Export</Button>
          </>
        }
        emptyState={<EmptyState icon={History} title="No audit entries yet" />}
      />
    </RequirePermission>
  );
}
