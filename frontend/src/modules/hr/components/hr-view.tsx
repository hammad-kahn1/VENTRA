"use client";

import { useQuery } from "@tanstack/react-query";
import { Building, CalendarDays, CalendarPlus, Download, Pencil, Plus, UserRound, UsersRound } from "lucide-react";
import { useMemo, useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { useAuth } from "@/components/shared/auth-provider";
import { ConfirmDialog } from "@/components/shared/confirm-dialog";
import { DetailList, DetailPanel } from "@/components/shared/detail-panel";
import { EmptyState } from "@/components/shared/empty-state";
import { ErrorState } from "@/components/shared/error-state";
import { StatCard } from "@/components/shared/stat-card";
import { StatusBadge } from "@/components/shared/status-badge";
import { DataTable } from "@/components/tables/data-table";
import { dataTableColumnHelper } from "@/components/tables/table-features";
import { Button } from "@/components/ui/button";
import { toast } from "@/components/ui/sonner";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useAction } from "@/hooks/use-action";
import { ApiError, apiFetch } from "@/lib/api/client";
import { keys, useDepartments, useEmployees, useInvalidate, useLeaveRequests, useUsers } from "@/lib/api/resources";
import type { Department, Employee, LeaveRequest } from "@/lib/api/types";
import { downloadCsv, formatDate, formatDateTime, humanize, todayIso } from "@/lib/utils";

import {
  DepartmentFormDialog,
  EMPLOYMENT_TYPES,
  EmployeeFormDialog,
  LEAVE_TYPES,
  LeaveDecisionDialog,
  LeaveRequestDialog,
} from "./hr-dialogs";

type EmployeeRow = Employee & { department_name: string };
type LeaveRow = LeaveRequest & { employee_name: string; employee_user_id: string | null };

const employmentLabel = (value: string) => EMPLOYMENT_TYPES.find((item) => item.value === value)?.label ?? humanize(value);
const leaveLabel = (value: string) => LEAVE_TYPES.find((item) => item.value === value)?.label ?? humanize(value);

const employeeHelper = dataTableColumnHelper<EmployeeRow>();
const leaveHelper = dataTableColumnHelper<LeaveRow>();
const departmentHelper = dataTableColumnHelper<Department>();

const employeeColumns = employeeHelper.columns([
  employeeHelper.accessor("employee_number", { header: "No.", cell: (info) => <span className="font-medium text-foreground">{info.getValue()}</span> }),
  employeeHelper.accessor("full_name", { header: "Name" }),
  employeeHelper.accessor("job_title", { header: "Job title", cell: (info) => info.getValue() || "—" }),
  employeeHelper.accessor("department_name", { header: "Department", filterFn: "equalsString" }),
  employeeHelper.accessor((row) => employmentLabel(row.employment_type), { id: "employment_type", header: "Type" }),
  employeeHelper.accessor((row) => humanize(row.status), { id: "status", header: "Status", cell: (info) => <StatusBadge status={info.getValue()} />, filterFn: "equalsString" }),
  employeeHelper.accessor("hire_date", { header: "Hired", cell: (info) => formatDate(info.getValue(), "short") }),
]);

const leaveColumns = (showEmployee: boolean) =>
  leaveHelper.columns([
    ...(showEmployee ? [leaveHelper.accessor("employee_name", { header: "Employee", cell: (info) => <span className="font-medium text-foreground">{info.getValue()}</span> })] : []),
    leaveHelper.accessor((row) => leaveLabel(row.leave_type), { id: "leave_type", header: "Type", filterFn: "equalsString" }),
    leaveHelper.accessor("start_date", { header: "From", cell: (info) => formatDate(info.getValue(), "short") }),
    leaveHelper.accessor("end_date", { header: "To", cell: (info) => formatDate(info.getValue(), "short") }),
    leaveHelper.accessor((row) => Number(row.days), { id: "days", header: "Days", meta: { align: "right" } }),
    leaveHelper.accessor((row) => humanize(row.status), { id: "status", header: "Status", cell: (info) => <StatusBadge status={info.getValue()} />, filterFn: "equalsString" }),
    leaveHelper.accessor("created_at", { header: "Requested", cell: (info) => formatDate(info.getValue(), "short") }),
  ]);
const allLeaveColumns = leaveColumns(true);
const ownLeaveColumns = leaveColumns(false);

const departmentColumns = departmentHelper.columns([
  departmentHelper.accessor("name", { header: "Department", cell: (info) => <span className="font-medium text-foreground">{info.getValue()}</span> }),
  departmentHelper.accessor("description", { header: "Description", cell: (info) => info.getValue() || "—" }),
  departmentHelper.accessor("employee_count", { header: "Employees", meta: { align: "right" } }),
  departmentHelper.accessor((row) => (row.is_active ? "Active" : "Inactive"), { id: "is_active", header: "Status", cell: (info) => <StatusBadge status={info.getValue()} /> }),
]);

const leaveStatusFilter = { columnId: "status", label: "Status", options: ["Pending", "Approved", "Rejected", "Cancelled"].map((value) => ({ value, label: value })) };
const leaveTypeFilter = { columnId: "leave_type", label: "Type", options: LEAVE_TYPES.map((item) => ({ value: item.label, label: item.label })) };

type HrTab = "employees" | "leave" | "departments" | "mine";

export function HrView() {
  const { can, user } = useAuth();
  const invalidate = useInvalidate();
  const canRead = can("hr:read");
  const canManage = can("hr:manage");
  const [tab, setTab] = useState<HrTab>(canRead ? "employees" : "mine");
  const [employeeForm, setEmployeeForm] = useState<{ employee: Employee | null } | null>(null);
  const [departmentForm, setDepartmentForm] = useState<{ department: Department | null } | null>(null);
  const [leaveForm, setLeaveForm] = useState<"hr" | "self" | null>(null);
  const [selectedEmployeeId, setSelectedEmployeeId] = useState<string | null>(null);
  const [selectedLeaveId, setSelectedLeaveId] = useState<string | null>(null);

  const employeesQuery = useEmployees();
  const departmentsQuery = useDepartments();
  const leaveQuery = useLeaveRequests();
  const usersQuery = useUsers();
  const me = useQuery({
    queryKey: ["hr", "me"],
    queryFn: async () => {
      try {
        return await apiFetch<Employee>("hr/me", { cache: "no-store" });
      } catch (cause) {
        if (cause instanceof ApiError && cause.status === 404) return null;
        throw cause;
      }
    },
  });
  const myLeave = useQuery({
    queryKey: [...keys.leave, "mine"],
    queryFn: () => apiFetch<LeaveRequest[]>("hr/me/leave-requests", { cache: "no-store" }),
    enabled: Boolean(me.data),
  });

  const departmentNames = useMemo(() => new Map((departmentsQuery.data ?? []).map((row) => [row.id, row.name])), [departmentsQuery.data]);
  const employees = useMemo<EmployeeRow[]>(
    () => (employeesQuery.data ?? []).map((row) => ({ ...row, department_name: row.department_id ? departmentNames.get(row.department_id) ?? "—" : "—" })),
    [employeesQuery.data, departmentNames],
  );
  const employeeById = useMemo(() => new Map(employees.map((row) => [row.id, row])), [employees]);
  const leave = useMemo<LeaveRow[]>(
    () =>
      (leaveQuery.data ?? []).map((row) => ({
        ...row,
        employee_name: employeeById.get(row.employee_id)?.full_name ?? "Employee",
        employee_user_id: employeeById.get(row.employee_id)?.user_id ?? null,
      })),
    [leaveQuery.data, employeeById],
  );
  const ownLeave = useMemo<LeaveRow[]>(
    () => (myLeave.data ?? []).map((row) => ({ ...row, employee_name: me.data?.full_name ?? "", employee_user_id: user?.id ?? null })),
    [myLeave.data, me.data, user],
  );
  const linkedUserIds = useMemo(() => new Set(employees.flatMap((row) => (row.user_id ? [row.user_id] : []))), [employees]);
  const today = todayIso();
  const pending = leave.filter((row) => row.status === "pending");
  const awayToday = leave.filter((row) => row.status === "approved" && row.start_date <= today && row.end_date >= today);

  return (
    <>
      <PageHeader
        title="Human resources"
        description={canRead ? "Employee records, departments and leave." : "Your employee record and leave requests."}
        breadcrumbs={[{ label: "Home", href: "/dashboard" }, { label: "HR" }]}
        actions={
          <>
            {me.data ? <Button variant="outline" onClick={() => setLeaveForm("self")}><CalendarPlus aria-hidden /> Request leave</Button> : null}
            {canManage ? <Button variant="outline" onClick={() => setDepartmentForm({ department: null })}><Building aria-hidden /> Add department</Button> : null}
            {canManage ? <Button onClick={() => setEmployeeForm({ employee: null })}><Plus aria-hidden /> Add employee</Button> : null}
          </>
        }
      />
      {canRead ? (
        <div className="mb-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <StatCard label="Active employees" value={String(employees.filter((row) => row.status !== "terminated").length)} icon={UsersRound} />
          <StatCard label="Away today" value={String(awayToday.length)} icon={CalendarDays} />
          <StatCard label="Leave awaiting decision" value={String(pending.length)} icon={CalendarPlus} />
          <StatCard label="Departments" value={String((departmentsQuery.data ?? []).filter((row) => row.is_active).length)} icon={Building} />
        </div>
      ) : null}
      <Tabs value={tab} onValueChange={(value) => setTab(value as HrTab)}>
        <TabsList aria-label="HR records">
          {canRead ? <TabsTrigger value="employees">Employees <span className="text-xs text-muted-foreground">{employees.length}</span></TabsTrigger> : null}
          {canRead ? <TabsTrigger value="leave">Leave requests {pending.length ? <span className="text-xs text-warning">{pending.length} pending</span> : null}</TabsTrigger> : null}
          {canRead ? <TabsTrigger value="departments">Departments</TabsTrigger> : null}
          <TabsTrigger value="mine">My leave</TabsTrigger>
        </TabsList>
        <TabsContent value="employees">
          <DataTable
            label="Employees"
            columns={employeeColumns}
            data={employees}
            isLoading={employeesQuery.isPending}
            error={employeesQuery.error}
            onRetry={() => void employeesQuery.refetch()}
            searchPlaceholder="Search employees…"
            filters={[
              { columnId: "status", label: "Status", options: ["Active", "On leave", "Terminated"].map((value) => ({ value, label: value })) },
              { columnId: "department_name", label: "Department", options: (departmentsQuery.data ?? []).map((row) => ({ value: row.name, label: row.name })) },
            ]}
            initialSorting={[{ id: "full_name", desc: false }]}
            onRowClick={(row) => setSelectedEmployeeId(row.id)}
            getRowLabel={(row) => row.full_name}
            toolbarActions={
              <Button variant="outline" size="sm" disabled={!employees.length} onClick={() => downloadCsv("employees", [
                { header: "Employee number", value: (row: EmployeeRow) => row.employee_number },
                { header: "Name", value: (row) => row.full_name },
                { header: "Email", value: (row) => row.email },
                { header: "Phone", value: (row) => row.phone },
                { header: "Job title", value: (row) => row.job_title },
                { header: "Department", value: (row) => row.department_name },
                { header: "Type", value: (row) => employmentLabel(row.employment_type) },
                { header: "Status", value: (row) => humanize(row.status) },
                { header: "Hire date", value: (row) => row.hire_date },
                { header: "Termination date", value: (row) => row.termination_date },
              ], employees)}><Download aria-hidden /> Export</Button>
            }
            emptyState={<EmptyState icon={UsersRound} title="No employees yet" description={canManage ? "Add your first employee record." : "Employee records appear here once HR adds them."} />}
          />
        </TabsContent>
        <TabsContent value="leave">
          <DataTable
            label="Leave requests"
            columns={allLeaveColumns}
            data={leave}
            isLoading={leaveQuery.isPending}
            error={leaveQuery.error}
            onRetry={() => void leaveQuery.refetch()}
            searchPlaceholder="Search by employee…"
            filters={[leaveStatusFilter, leaveTypeFilter]}
            initialSorting={[{ id: "start_date", desc: true }]}
            onRowClick={(row) => setSelectedLeaveId(row.id)}
            getRowLabel={(row) => `${row.employee_name} leave`}
            toolbarActions={
              <>
                {canManage ? <Button variant="outline" size="sm" onClick={() => setLeaveForm("hr")}><Plus aria-hidden /> Record leave</Button> : null}
                <Button variant="outline" size="sm" disabled={!leave.length} onClick={() => downloadCsv("leave-requests", [
                  { header: "Employee", value: (row: LeaveRow) => row.employee_name },
                  { header: "Type", value: (row) => leaveLabel(row.leave_type) },
                  { header: "From", value: (row) => row.start_date },
                  { header: "To", value: (row) => row.end_date },
                  { header: "Days", value: (row) => row.days },
                  { header: "Status", value: (row) => humanize(row.status) },
                  { header: "Reason", value: (row) => row.reason },
                  { header: "Decision note", value: (row) => row.decision_note },
                ], leave)}><Download aria-hidden /> Export</Button>
              </>
            }
            emptyState={<EmptyState icon={CalendarDays} title="No leave requests" />}
          />
        </TabsContent>
        <TabsContent value="departments">
          <DataTable
            label="Departments"
            columns={departmentColumns}
            data={departmentsQuery.data}
            isLoading={departmentsQuery.isPending}
            error={departmentsQuery.error}
            onRetry={() => void departmentsQuery.refetch()}
            searchPlaceholder="Search departments…"
            initialSorting={[{ id: "name", desc: false }]}
            onRowClick={canManage ? (row) => setDepartmentForm({ department: row }) : undefined}
            getRowLabel={(row) => `Edit ${row.name}`}
            emptyState={<EmptyState icon={Building} title="No departments" description="Departments group employees for reporting and leave approval." />}
          />
        </TabsContent>
        <TabsContent value="mine">
          {me.isPending ? (
            <p className="text-sm text-muted-foreground">Loading your record…</p>
          ) : me.error ? (
            <ErrorState error={me.error} onRetry={() => void me.refetch()} />
          ) : !me.data ? (
            <EmptyState icon={UserRound} title="No employee record is linked to your account" description="Ask HR to link your sign-in account to your employee record so you can request leave here." />
          ) : (
            <div className="grid gap-6 xl:grid-cols-3">
              <section className="rounded-xl border border-border bg-card p-5">
                <h2 className="mb-3 text-base font-semibold">{me.data.full_name}</h2>
                <DetailList items={[
                  { label: "Employee number", value: me.data.employee_number },
                  { label: "Job title", value: me.data.job_title || "—" },
                  { label: "Status", value: <StatusBadge status={humanize(me.data.status)} /> },
                  { label: "Type", value: employmentLabel(me.data.employment_type) },
                  { label: "Hired", value: formatDate(me.data.hire_date) },
                ]} />
              </section>
              <div className="xl:col-span-2">
                <DataTable
                  label="My leave requests"
                  columns={ownLeaveColumns}
                  data={ownLeave}
                  isLoading={myLeave.isPending}
                  error={myLeave.error}
                  onRetry={() => void myLeave.refetch()}
                  filters={[leaveStatusFilter]}
                  initialSorting={[{ id: "start_date", desc: true }]}
                  onRowClick={(row) => setSelectedLeaveId(`mine:${row.id}`)}
                  getRowLabel={(row) => `Leave from ${row.start_date}`}
                  emptyState={<EmptyState icon={CalendarDays} title="No leave requests yet" action={<Button onClick={() => setLeaveForm("self")}><CalendarPlus aria-hidden /> Request leave</Button>} />}
                />
              </div>
            </div>
          )}
        </TabsContent>
      </Tabs>

      {employeeForm ? (
        <EmployeeFormDialog
          open
          employee={employeeForm.employee}
          departments={departmentsQuery.data ?? []}
          users={usersQuery.data ?? []}
          linkedUserIds={linkedUserIds}
          onOpenChange={(open) => (open ? undefined : setEmployeeForm(null))}
          onSaved={(employee) => {
            void invalidate(keys.employees, keys.departments, ["hr", "me"]);
            toast.success(employeeForm.employee ? "Employee saved" : "Employee added", { description: employee.full_name });
            setEmployeeForm(null);
          }}
        />
      ) : null}
      {departmentForm ? (
        <DepartmentFormDialog
          open
          department={departmentForm.department}
          onOpenChange={(open) => (open ? undefined : setDepartmentForm(null))}
          onSaved={(department) => {
            void invalidate(keys.departments);
            toast.success(departmentForm.department ? "Department saved" : "Department added", { description: department.name });
            setDepartmentForm(null);
          }}
        />
      ) : null}
      {leaveForm ? (
        <LeaveRequestDialog
          open
          employees={leaveForm === "hr" ? employeesQuery.data ?? [] : undefined}
          onOpenChange={(open) => (open ? undefined : setLeaveForm(null))}
          onSaved={() => {
            void invalidate(keys.leave);
            toast.success("Leave request submitted", { description: "An approver has been notified." });
            setLeaveForm(null);
          }}
        />
      ) : null}
      <EmployeeDetail
        employee={selectedEmployeeId ? employeeById.get(selectedEmployeeId) ?? null : null}
        leave={leave.filter((row) => row.employee_id === selectedEmployeeId)}
        accountLabel={(id) => {
          const account = usersQuery.data?.find((row) => row.id === id);
          return account ? account.full_name || account.email : "Linked";
        }}
        onClose={() => setSelectedEmployeeId(null)}
        onEdit={(employee) => setEmployeeForm({ employee })}
      />
      <LeaveDetail
        request={
          selectedLeaveId?.startsWith("mine:")
            ? ownLeave.find((row) => `mine:${row.id}` === selectedLeaveId) ?? null
            : leave.find((row) => row.id === selectedLeaveId) ?? null
        }
        own={Boolean(selectedLeaveId?.startsWith("mine:"))}
        onClose={() => setSelectedLeaveId(null)}
      />
    </>
  );
}

function EmployeeDetail({
  employee,
  leave,
  accountLabel,
  onClose,
  onEdit,
}: {
  employee: EmployeeRow | null;
  leave: LeaveRow[];
  accountLabel: (id: string) => string;
  onClose: () => void;
  onEdit: (employee: Employee) => void;
}) {
  const { can } = useAuth();
  return (
    <DetailPanel
      open={employee !== null}
      onOpenChange={(open) => (open ? undefined : onClose())}
      title={employee?.full_name ?? "Employee"}
      description={employee ? `${employee.employee_number}${employee.job_title ? ` · ${employee.job_title}` : ""}` : undefined}
      meta={employee ? <StatusBadge status={humanize(employee.status)} /> : null}
      footer={employee && can("hr:manage") ? <Button variant="outline" onClick={() => onEdit(employee)}><Pencil aria-hidden /> Edit</Button> : null}
    >
      {employee ? (
        <>
          <DetailList items={[
            { label: "Department", value: employee.department_name },
            { label: "Type", value: employmentLabel(employee.employment_type) },
            { label: "Email", value: employee.email || "—" },
            { label: "Phone", value: employee.phone || "—" },
            { label: "Hire date", value: formatDate(employee.hire_date) },
            ...(employee.termination_date ? [{ label: "Termination date", value: formatDate(employee.termination_date) }] : []),
            { label: "Sign-in account", value: employee.user_id ? accountLabel(employee.user_id) : "Not linked" },
            { label: "Notes", value: <span className="whitespace-pre-line">{employee.notes || "—"}</span> },
          ]} />
          <section className="mt-6">
            <h3 className="mb-2 text-sm font-semibold">Leave history</h3>
            {leave.length === 0 ? <p className="text-sm text-muted-foreground">No leave requests.</p> : (
              <ul className="divide-y divide-border rounded-lg border border-border text-sm">
                {leave.slice(0, 15).map((row) => (
                  <li key={row.id} className="flex items-center justify-between gap-3 px-3 py-2">
                    <span>
                      <span className="font-medium">{leaveLabel(row.leave_type)}</span>
                      <span className="text-muted-foreground"> · {formatDate(row.start_date, "short")} – {formatDate(row.end_date, "short")} · {Number(row.days)} days</span>
                    </span>
                    <StatusBadge status={humanize(row.status)} />
                  </li>
                ))}
              </ul>
            )}
          </section>
        </>
      ) : null}
    </DetailPanel>
  );
}

function LeaveDetail({ request, own, onClose }: { request: LeaveRow | null; own: boolean; onClose: () => void }) {
  const { can, user } = useAuth();
  const invalidate = useInvalidate();
  const { busy, run } = useAction();
  const [decision, setDecision] = useState<"approve" | "reject" | null>(null);
  const [confirmCancel, setConfirmCancel] = useState(false);
  const today = todayIso();
  const isOwn = own || (request?.employee_user_id !== null && request?.employee_user_id === user?.id);
  const cancellable = request && (request.status === "pending" || (request.status === "approved" && request.start_date > today));
  const canCancel = cancellable && (own || can("hr:manage"));

  async function cancel() {
    if (!request) return;
    const path = own ? `hr/me/leave-requests/${request.id}/cancel` : `hr/leave-requests/${request.id}/cancel`;
    const ok = await run(() => apiFetch(path, { method: "POST" }), {
      success: "Leave request cancelled",
      error: "The leave request could not be cancelled",
    });
    if (!ok) throw new Error("not cancelled");
    await invalidate(keys.leave, keys.employees);
  }

  return (
    <>
      <DetailPanel
        open={request !== null}
        onOpenChange={(open) => (open ? undefined : onClose())}
        title={request ? leaveLabel(request.leave_type) : "Leave request"}
        description={request ? (own ? "Your request" : request.employee_name) : undefined}
        meta={request ? <StatusBadge status={humanize(request.status)} /> : null}
        footer={
          request ? (
            <>
              {canCancel ? <Button variant="outline" className="text-danger hover:bg-danger-soft" disabled={busy} onClick={() => setConfirmCancel(true)}>Cancel request</Button> : null}
              {request.status === "pending" && !isOwn && can("leave:approve") ? (
                <>
                  <Button variant="outline" onClick={() => setDecision("reject")}>Reject</Button>
                  <Button onClick={() => setDecision("approve")}>Approve</Button>
                </>
              ) : null}
            </>
          ) : null
        }
      >
        {request ? (
          <DetailList items={[
            { label: "From", value: formatDate(request.start_date) },
            { label: "To", value: formatDate(request.end_date) },
            { label: "Days", value: `${Number(request.days)} calendar days` },
            { label: "Reason", value: <span className="whitespace-pre-line">{request.reason || "—"}</span> },
            { label: "Requested", value: formatDateTime(request.created_at) },
            ...(request.decided_at ? [{ label: "Decided", value: formatDateTime(request.decided_at) }] : []),
            ...(request.decision_note ? [{ label: "Decision note", value: <span className="whitespace-pre-line">{request.decision_note}</span> }] : []),
            ...(request.status === "pending" && isOwn && !own ? [{ label: "Approval", value: "Another approver must decide your own request." }] : []),
          ]} />
        ) : null}
      </DetailPanel>
      {request && decision ? (
        <LeaveDecisionDialog
          open
          request={request}
          decision={decision}
          employeeName={request.employee_name}
          onOpenChange={(open) => (open ? undefined : setDecision(null))}
          onSaved={() => {
            void invalidate(keys.leave, keys.employees);
            toast.success(decision === "approve" ? "Leave approved" : "Leave rejected", { description: `${request.employee_name} has been notified.` });
            setDecision(null);
          }}
        />
      ) : null}
      <ConfirmDialog
        open={confirmCancel}
        onOpenChange={setConfirmCancel}
        title="Cancel this leave request?"
        description="The request is withdrawn. A new request is needed to take this leave."
        confirmLabel="Cancel request"
        destructive
        onConfirm={cancel}
      />
    </>
  );
}
