"use client";

import { useState } from "react";

import { RecordSelect } from "@/components/forms/record-select";
import { Field } from "@/components/shared/field";
import { FormDialog } from "@/components/shared/form-dialog";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { errorMessage } from "@/hooks/use-action";
import { apiFetch } from "@/lib/api/client";
import type { Department, Employee, EmployeeStatus, EmploymentType, LeaveRequest, LeaveType, UserAccount } from "@/lib/api/types";
import { daysBetween, todayIso } from "@/lib/utils";
import { CheckboxField } from "@/modules/inventory/components/product-form-dialog";

export const EMPLOYMENT_TYPES: { value: EmploymentType; label: string }[] = [
  { value: "full_time", label: "Full time" },
  { value: "part_time", label: "Part time" },
  { value: "contractor", label: "Contractor" },
  { value: "intern", label: "Intern" },
];

export const EMPLOYEE_STATUSES: { value: EmployeeStatus; label: string }[] = [
  { value: "active", label: "Active" },
  { value: "on_leave", label: "On leave" },
  { value: "terminated", label: "Terminated" },
];

export const LEAVE_TYPES: { value: LeaveType; label: string }[] = [
  { value: "annual", label: "Annual leave" },
  { value: "sick", label: "Sick leave" },
  { value: "unpaid", label: "Unpaid leave" },
  { value: "parental", label: "Parental leave" },
  { value: "other", label: "Other" },
];

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export function DepartmentFormDialog({
  open,
  department,
  onOpenChange,
  onSaved,
}: {
  open: boolean;
  department: Department | null;
  onOpenChange: (open: boolean) => void;
  onSaved: (department: Department) => void;
}) {
  const [name, setName] = useState(department?.name ?? "");
  const [description, setDescription] = useState(department?.description ?? "");
  const [isActive, setIsActive] = useState(department?.is_active ?? true);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  async function submit() {
    setError("");
    if (!name.trim()) return setError("Enter the department name.");
    setSaving(true);
    try {
      const saved = await apiFetch<Department>(department ? `hr/departments/${department.id}` : "hr/departments", {
        method: department ? "PUT" : "POST",
        body: { name: name.trim(), description: description.trim() || null, is_active: isActive },
      });
      onSaved(saved);
    } catch (cause) {
      setError(errorMessage(cause, "The department could not be saved."));
    } finally {
      setSaving(false);
    }
  }

  return (
    <FormDialog
      open={open}
      onOpenChange={onOpenChange}
      title={department ? `Edit ${department.name}` : "Add department"}
      submitLabel={department ? "Save department" : "Add department"}
      submitting={saving}
      error={error}
      onSubmit={submit}
    >
      <div className="grid gap-4">
        <Field label="Name" required>
          <Input value={name} maxLength={120} onChange={(event) => setName(event.target.value)} autoFocus />
        </Field>
        <Field label="Description">
          <Textarea rows={2} value={description} maxLength={2000} onChange={(event) => setDescription(event.target.value)} />
        </Field>
        <CheckboxField label="Active" hint="Inactive departments cannot receive new employees." checked={isActive} onChange={setIsActive} />
      </div>
    </FormDialog>
  );
}

export function EmployeeFormDialog({
  open,
  employee,
  departments,
  users,
  linkedUserIds,
  onOpenChange,
  onSaved,
}: {
  open: boolean;
  employee: Employee | null;
  departments: Department[];
  /** Sign-in accounts that can be linked; empty when the viewer cannot read users. */
  users: UserAccount[];
  linkedUserIds: Set<string>;
  onOpenChange: (open: boolean) => void;
  onSaved: (employee: Employee) => void;
}) {
  const [values, setValues] = useState({
    employee_number: employee?.employee_number ?? "",
    full_name: employee?.full_name ?? "",
    email: employee?.email ?? "",
    phone: employee?.phone ?? "",
    job_title: employee?.job_title ?? "",
    notes: employee?.notes ?? "",
    hire_date: employee?.hire_date ?? todayIso(),
    termination_date: employee?.termination_date ?? "",
  });
  const [departmentId, setDepartmentId] = useState(employee?.department_id ?? "");
  const [userId, setUserId] = useState(employee?.user_id ?? "");
  const [employmentType, setEmploymentType] = useState<EmploymentType>(employee?.employment_type ?? "full_time");
  const [status, setStatus] = useState<EmployeeStatus>(employee?.status ?? "active");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const set = (field: keyof typeof values) => (event: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) =>
    setValues((current) => ({ ...current, [field]: event.target.value }));

  const departmentOptions = departments
    .filter((row) => row.is_active || row.id === employee?.department_id)
    .map((row) => ({ value: row.id, label: row.name }));
  const userOptions = users
    .filter((row) => row.id === employee?.user_id || (row.is_active && !linkedUserIds.has(row.id)))
    .map((row) => ({ value: row.id, label: row.full_name ? `${row.full_name} (${row.email})` : row.email }));

  async function submit() {
    setError("");
    if (!values.employee_number.trim()) return setError("Enter an employee number.");
    if (!values.full_name.trim()) return setError("Enter the employee’s full name.");
    if (values.email.trim() && !EMAIL_PATTERN.test(values.email.trim())) return setError("Enter a valid email address.");
    if (!values.hire_date) return setError("Enter the hire date.");
    if (status === "terminated" && !values.termination_date) return setError("Enter the termination date.");
    if (status === "terminated" && values.termination_date < values.hire_date) {
      return setError("The termination date cannot be before the hire date.");
    }
    setSaving(true);
    try {
      const saved = await apiFetch<Employee>(employee ? `hr/employees/${employee.id}` : "hr/employees", {
        method: employee ? "PUT" : "POST",
        body: {
          employee_number: values.employee_number.trim(),
          full_name: values.full_name.trim(),
          email: values.email.trim() || null,
          phone: values.phone.trim() || null,
          job_title: values.job_title.trim() || null,
          notes: values.notes.trim() || null,
          department_id: departmentId || null,
          // Keep an existing link when the viewer cannot see user accounts.
          user_id: users.length ? userId || null : employee?.user_id ?? null,
          employment_type: employmentType,
          status,
          hire_date: values.hire_date,
          termination_date: status === "terminated" ? values.termination_date : null,
        },
      });
      onSaved(saved);
    } catch (cause) {
      setError(errorMessage(cause, "The employee could not be saved."));
    } finally {
      setSaving(false);
    }
  }

  return (
    <FormDialog
      open={open}
      onOpenChange={onOpenChange}
      title={employee ? `Edit ${employee.full_name}` : "Add employee"}
      description="An employee record holds HR details; linking a sign-in account lets the person request leave themselves."
      submitLabel={employee ? "Save employee" : "Add employee"}
      submitting={saving}
      error={error}
      onSubmit={submit}
      size="lg"
    >
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Employee number" required>
          <Input value={values.employee_number} maxLength={32} onChange={set("employee_number")} autoFocus />
        </Field>
        <Field label="Full name" required>
          <Input value={values.full_name} maxLength={200} onChange={set("full_name")} />
        </Field>
        <Field label="Work email"><Input type="email" value={values.email} maxLength={320} onChange={set("email")} /></Field>
        <Field label="Phone"><Input value={values.phone} maxLength={50} onChange={set("phone")} /></Field>
        <Field label="Job title"><Input value={values.job_title} maxLength={120} onChange={set("job_title")} /></Field>
        <Field label="Department">
          <RecordSelect value={departmentId} onChange={setDepartmentId} options={departmentOptions} noneLabel="No department" />
        </Field>
        <Field label="Employment type" required>
          <RecordSelect value={employmentType} onChange={(value) => setEmploymentType(value as EmploymentType)} options={EMPLOYMENT_TYPES} />
        </Field>
        <Field label="Status" required>
          <RecordSelect value={status} onChange={(value) => setStatus(value as EmployeeStatus)} options={EMPLOYEE_STATUSES} />
        </Field>
        <Field label="Hire date" required>
          <Input type="date" value={values.hire_date} onChange={set("hire_date")} />
        </Field>
        {status === "terminated" ? (
          <Field label="Termination date" required>
            <Input type="date" value={values.termination_date} min={values.hire_date} onChange={set("termination_date")} />
          </Field>
        ) : null}
        {users.length ? (
          <Field label="Sign-in account" hint="Each account can belong to one employee." className="sm:col-span-2">
            <RecordSelect value={userId} onChange={setUserId} options={userOptions} noneLabel="Not linked" />
          </Field>
        ) : null}
        <Field label="Notes" className="sm:col-span-2">
          <Textarea rows={2} value={values.notes} maxLength={4000} onChange={set("notes")} />
        </Field>
      </div>
    </FormDialog>
  );
}

/** Creates a leave request; with `employees`, HR picks whom it is for, otherwise it is the viewer's own. */
export function LeaveRequestDialog({
  open,
  employees,
  onOpenChange,
  onSaved,
}: {
  open: boolean;
  employees?: Employee[];
  onOpenChange: (open: boolean) => void;
  onSaved: (request: LeaveRequest) => void;
}) {
  const [employeeId, setEmployeeId] = useState("");
  const [leaveType, setLeaveType] = useState<LeaveType>("annual");
  const [startDate, setStartDate] = useState(todayIso);
  const [endDate, setEndDate] = useState(todayIso);
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const forOthers = employees !== undefined;
  const days = startDate && endDate && endDate >= startDate ? daysBetween(startDate, endDate) + 1 : 0;

  async function submit() {
    setError("");
    if (forOthers && !employeeId) return setError("Choose the employee.");
    if (!startDate || !endDate) return setError("Enter the first and last day of leave.");
    if (endDate < startDate) return setError("The last day cannot be before the first day.");
    if (days > 366) return setError("A leave request cannot exceed one year.");
    setSaving(true);
    try {
      const saved = await apiFetch<LeaveRequest>(forOthers ? "hr/leave-requests" : "hr/me/leave-requests", {
        method: "POST",
        body: {
          ...(forOthers ? { employee_id: employeeId } : {}),
          leave_type: leaveType,
          start_date: startDate,
          end_date: endDate,
          reason: reason.trim() || null,
        },
      });
      onSaved(saved);
    } catch (cause) {
      setError(errorMessage(cause, "The leave request could not be submitted."));
    } finally {
      setSaving(false);
    }
  }

  return (
    <FormDialog
      open={open}
      onOpenChange={onOpenChange}
      title={forOthers ? "Record leave request" : "Request leave"}
      description="Leave is counted in calendar days, including the first and last day. An approver is notified."
      submitLabel="Submit request"
      submitting={saving}
      error={error}
      onSubmit={submit}
    >
      <div className="grid gap-4 sm:grid-cols-2">
        {forOthers ? (
          <Field label="Employee" required className="sm:col-span-2">
            <RecordSelect
              value={employeeId}
              onChange={setEmployeeId}
              options={(employees ?? []).filter((row) => row.status !== "terminated").map((row) => ({ value: row.id, label: `${row.full_name} (${row.employee_number})` }))}
              placeholder="Choose an employee…"
            />
          </Field>
        ) : null}
        <Field label="Type" required className="sm:col-span-2">
          <RecordSelect value={leaveType} onChange={(value) => setLeaveType(value as LeaveType)} options={LEAVE_TYPES} />
        </Field>
        <Field label="First day" required>
          <Input type="date" value={startDate} onChange={(event) => setStartDate(event.target.value)} />
        </Field>
        <Field label="Last day" required hint={days ? `${days} calendar day${days === 1 ? "" : "s"}` : undefined}>
          <Input type="date" value={endDate} min={startDate} onChange={(event) => setEndDate(event.target.value)} />
        </Field>
        <Field label="Reason" className="sm:col-span-2">
          <Textarea rows={2} value={reason} maxLength={2000} onChange={(event) => setReason(event.target.value)} />
        </Field>
      </div>
    </FormDialog>
  );
}

export function LeaveDecisionDialog({
  open,
  request,
  decision,
  employeeName,
  onOpenChange,
  onSaved,
}: {
  open: boolean;
  request: LeaveRequest;
  decision: "approve" | "reject";
  employeeName: string;
  onOpenChange: (open: boolean) => void;
  onSaved: (request: LeaveRequest) => void;
}) {
  const [note, setNote] = useState("");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  async function submit() {
    setError("");
    if (decision === "reject" && !note.trim()) return setError("Give the employee a reason for the rejection.");
    setSaving(true);
    try {
      const saved = await apiFetch<LeaveRequest>(`hr/leave-requests/${request.id}/${decision}`, {
        method: "POST",
        body: { decision_note: note.trim() || null },
      });
      onSaved(saved);
    } catch (cause) {
      setError(errorMessage(cause, "The decision could not be saved."));
    } finally {
      setSaving(false);
    }
  }

  return (
    <FormDialog
      open={open}
      onOpenChange={onOpenChange}
      title={decision === "approve" ? "Approve leave" : "Reject leave"}
      description={`${employeeName} · ${request.start_date} to ${request.end_date} (${Number(request.days)} days)`}
      submitLabel={decision === "approve" ? "Approve" : "Reject"}
      submitting={saving}
      error={error}
      onSubmit={submit}
    >
      <Field label={decision === "approve" ? "Note (optional)" : "Reason"} required={decision === "reject"}>
        <Textarea rows={3} value={note} maxLength={2000} onChange={(event) => setNote(event.target.value)} autoFocus />
      </Field>
    </FormDialog>
  );
}
