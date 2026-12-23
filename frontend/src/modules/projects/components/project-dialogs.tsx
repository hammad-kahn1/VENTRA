"use client";

import { useState } from "react";

import { RecordSelect } from "@/components/forms/record-select";
import { Field } from "@/components/shared/field";
import { FormDialog } from "@/components/shared/form-dialog";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { errorMessage } from "@/hooks/use-action";
import { apiFetch } from "@/lib/api/client";
import type { Customer, Project, ProjectStatus, ProjectTask, TaskPriority, TaskStatus, UserAccount } from "@/lib/api/types";

export const PROJECT_STATUSES: { value: ProjectStatus; label: string }[] = [
  { value: "planned", label: "Planned" },
  { value: "active", label: "Active" },
  { value: "on_hold", label: "On hold" },
  { value: "completed", label: "Completed" },
  { value: "cancelled", label: "Cancelled" },
];
export const TASK_STATUSES: { value: TaskStatus; label: string }[] = [
  { value: "todo", label: "To do" },
  { value: "in_progress", label: "In progress" },
  { value: "done", label: "Done" },
];
export const TASK_PRIORITIES: { value: TaskPriority; label: string }[] = [
  { value: "low", label: "Low" },
  { value: "medium", label: "Medium" },
  { value: "high", label: "High" },
];

const MONEY_PATTERN = /^\d{1,12}(\.\d{1,2})?$/;

const userLabel = (row: UserAccount) => (row.full_name ? `${row.full_name} (${row.email})` : row.email);

export function ProjectFormDialog({
  open,
  project,
  customers,
  users,
  onOpenChange,
  onSaved,
}: {
  open: boolean;
  project: Project | null;
  customers: Customer[];
  users: UserAccount[];
  onOpenChange: (open: boolean) => void;
  onSaved: (project: Project) => void;
}) {
  const [code, setCode] = useState(project?.code ?? "");
  const [name, setName] = useState(project?.name ?? "");
  const [description, setDescription] = useState(project?.description ?? "");
  const [customerId, setCustomerId] = useState(project?.customer_id ?? "");
  const [managerId, setManagerId] = useState(project?.manager_id ?? "");
  const [status, setStatus] = useState<ProjectStatus>(project?.status ?? "planned");
  const [startDate, setStartDate] = useState(project?.start_date ?? "");
  const [dueDate, setDueDate] = useState(project?.due_date ?? "");
  const [budget, setBudget] = useState(project?.budget ?? "");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  async function submit() {
    setError("");
    if (!code.trim()) return setError("Enter a project code.");
    if (!name.trim()) return setError("Enter the project name.");
    if (startDate && dueDate && dueDate < startDate) return setError("The due date cannot be before the start date.");
    if (budget.trim() && !MONEY_PATTERN.test(budget.trim())) return setError("The budget must be a positive amount with at most two decimals.");
    setSaving(true);
    try {
      const saved = await apiFetch<Project>(project ? `projects/${project.id}` : "projects", {
        method: project ? "PUT" : "POST",
        body: {
          code: code.trim(),
          name: name.trim(),
          description: description.trim() || null,
          // Keep existing links the viewer cannot see options for.
          customer_id: customers.length ? customerId || null : project?.customer_id ?? null,
          manager_id: users.length ? managerId || null : project?.manager_id ?? null,
          status,
          start_date: startDate || null,
          due_date: dueDate || null,
          budget: budget.trim() || null,
        },
      });
      onSaved(saved);
    } catch (cause) {
      setError(errorMessage(cause, "The project could not be saved."));
    } finally {
      setSaving(false);
    }
  }

  return (
    <FormDialog
      open={open}
      onOpenChange={onOpenChange}
      title={project ? `Edit ${project.code}` : "New project"}
      description="Completed and cancelled projects are closed: their tasks can no longer change."
      submitLabel={project ? "Save project" : "Create project"}
      submitting={saving}
      error={error}
      onSubmit={submit}
      size="lg"
    >
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Code" required hint="Unique, stored in upper case.">
          <Input value={code} maxLength={32} onChange={(event) => setCode(event.target.value)} autoFocus />
        </Field>
        <Field label="Name" required>
          <Input value={name} maxLength={200} onChange={(event) => setName(event.target.value)} />
        </Field>
        <Field label="Status" required>
          <RecordSelect value={status} onChange={(value) => setStatus(value as ProjectStatus)} options={PROJECT_STATUSES} />
        </Field>
        <Field label="Budget">
          <Input inputMode="decimal" value={budget} onChange={(event) => setBudget(event.target.value)} />
        </Field>
        <Field label="Start date">
          <Input type="date" value={startDate} onChange={(event) => setStartDate(event.target.value)} />
        </Field>
        <Field label="Due date">
          <Input type="date" value={dueDate} min={startDate || undefined} onChange={(event) => setDueDate(event.target.value)} />
        </Field>
        {customers.length ? (
          <Field label="Customer">
            <RecordSelect
              value={customerId}
              onChange={setCustomerId}
              options={customers.filter((row) => row.is_active || row.id === project?.customer_id).map((row) => ({ value: row.id, label: row.name }))}
              noneLabel="Internal project"
            />
          </Field>
        ) : null}
        {users.length ? (
          <Field label="Project manager">
            <RecordSelect
              value={managerId}
              onChange={setManagerId}
              options={users.filter((row) => row.is_active || row.id === project?.manager_id).map((row) => ({ value: row.id, label: userLabel(row) }))}
              noneLabel="No manager"
            />
          </Field>
        ) : null}
        <Field label="Description" className="sm:col-span-2">
          <Textarea rows={3} value={description} maxLength={4000} onChange={(event) => setDescription(event.target.value)} />
        </Field>
      </div>
    </FormDialog>
  );
}

export function TaskFormDialog({
  open,
  projectId,
  task,
  users,
  onOpenChange,
  onSaved,
}: {
  open: boolean;
  projectId: string;
  task: ProjectTask | null;
  users: UserAccount[];
  onOpenChange: (open: boolean) => void;
  onSaved: (task: ProjectTask) => void;
}) {
  const [title, setTitle] = useState(task?.title ?? "");
  const [description, setDescription] = useState(task?.description ?? "");
  const [status, setStatus] = useState<TaskStatus>(task?.status ?? "todo");
  const [priority, setPriority] = useState<TaskPriority>(task?.priority ?? "medium");
  const [assigneeId, setAssigneeId] = useState(task?.assignee_id ?? "");
  const [dueDate, setDueDate] = useState(task?.due_date ?? "");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  async function submit() {
    setError("");
    if (!title.trim()) return setError("Enter the task title.");
    setSaving(true);
    try {
      const saved = await apiFetch<ProjectTask>(task ? `projects/${projectId}/tasks/${task.id}` : `projects/${projectId}/tasks`, {
        method: task ? "PUT" : "POST",
        body: {
          title: title.trim(),
          description: description.trim() || null,
          status,
          priority,
          assignee_id: users.length ? assigneeId || null : task?.assignee_id ?? null,
          due_date: dueDate || null,
        },
      });
      onSaved(saved);
    } catch (cause) {
      setError(errorMessage(cause, "The task could not be saved."));
    } finally {
      setSaving(false);
    }
  }

  return (
    <FormDialog
      open={open}
      onOpenChange={onOpenChange}
      title={task ? "Edit task" : "Add task"}
      description="The assignee is notified and can update the task’s progress from My tasks."
      submitLabel={task ? "Save task" : "Add task"}
      submitting={saving}
      error={error}
      onSubmit={submit}
      size="lg"
    >
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Title" required className="sm:col-span-2">
          <Input value={title} maxLength={200} onChange={(event) => setTitle(event.target.value)} autoFocus />
        </Field>
        <Field label="Status" required>
          <RecordSelect value={status} onChange={(value) => setStatus(value as TaskStatus)} options={TASK_STATUSES} />
        </Field>
        <Field label="Priority" required>
          <RecordSelect value={priority} onChange={(value) => setPriority(value as TaskPriority)} options={TASK_PRIORITIES} />
        </Field>
        {users.length ? (
          <Field label="Assignee">
            <RecordSelect
              value={assigneeId}
              onChange={setAssigneeId}
              options={users.filter((row) => row.is_active || row.id === task?.assignee_id).map((row) => ({ value: row.id, label: userLabel(row) }))}
              noneLabel="Unassigned"
            />
          </Field>
        ) : null}
        <Field label="Due date">
          <Input type="date" value={dueDate} onChange={(event) => setDueDate(event.target.value)} />
        </Field>
        <Field label="Description" className="sm:col-span-2">
          <Textarea rows={3} value={description} maxLength={4000} onChange={(event) => setDescription(event.target.value)} />
        </Field>
      </div>
    </FormDialog>
  );
}
