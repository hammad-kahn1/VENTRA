"use client";

import { useQuery } from "@tanstack/react-query";
import { CheckCircle2, Download, FolderKanban, ListTodo, Pencil, Play, Plus, RotateCcw, Trash2 } from "lucide-react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useMemo, useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { useAuth } from "@/components/shared/auth-provider";
import { ConfirmDialog } from "@/components/shared/confirm-dialog";
import { DetailList, DetailPanel } from "@/components/shared/detail-panel";
import { EmptyState } from "@/components/shared/empty-state";
import { StatCard } from "@/components/shared/stat-card";
import { StatusBadge } from "@/components/shared/status-badge";
import { DataTable } from "@/components/tables/data-table";
import { dataTableColumnHelper } from "@/components/tables/table-features";
import { Button } from "@/components/ui/button";
import { toast } from "@/components/ui/sonner";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useAction } from "@/hooks/use-action";
import { apiFetch } from "@/lib/api/client";
import { keys, useCustomers, useInvalidate, useProjects, useUsers } from "@/lib/api/resources";
import type { MyTask, Project, ProjectTask, TaskStatus } from "@/lib/api/types";
import { downloadCsv, formatDate, formatMoney, humanize, todayIso } from "@/lib/utils";

import { PROJECT_STATUSES, ProjectFormDialog, TASK_STATUSES, TaskFormDialog } from "./project-dialogs";

type ProjectRow = Project & { customer_name: string; manager_name: string; progress: number };

const taskLabel = (status: TaskStatus) => TASK_STATUSES.find((item) => item.value === status)?.label ?? humanize(status);
const CLOSED = new Set(["completed", "cancelled"]);

const projectHelper = dataTableColumnHelper<ProjectRow>();
const myTaskHelper = dataTableColumnHelper<MyTask>();

const projectColumns = projectHelper.columns([
  projectHelper.accessor("code", { header: "Code", cell: (info) => <span className="font-medium text-foreground">{info.getValue()}</span> }),
  projectHelper.accessor("name", { header: "Project" }),
  projectHelper.accessor("customer_name", { header: "Customer" }),
  projectHelper.accessor("manager_name", { header: "Manager" }),
  projectHelper.accessor((row) => humanize(row.status), { id: "status", header: "Status", cell: (info) => <StatusBadge status={info.getValue()} />, filterFn: "equalsString" }),
  projectHelper.accessor((row) => row.due_date ?? "", { id: "due_date", header: "Due", cell: (info) => (info.getValue() ? formatDate(info.getValue(), "short") : "—") }),
  projectHelper.accessor("progress", {
    header: "Progress",
    cell: (info) => {
      const row = info.row.original;
      return (
        <span className="flex items-center gap-2">
          <span className="h-1.5 w-16 overflow-hidden rounded-full bg-muted" aria-hidden>
            <span className="block h-full rounded-full bg-primary" style={{ width: `${info.getValue()}%` }} />
          </span>
          <span className="text-xs tabular-nums text-muted-foreground">{row.completed_task_count}/{row.task_count}</span>
        </span>
      );
    },
  }),
]);

type ProjectsTab = "projects" | "my-tasks";

export function ProjectsView() {
  const { can } = useAuth();
  const invalidate = useInvalidate();
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const canRead = can("projects:read");
  const requested = searchParams.get("tab");
  const tab: ProjectsTab = requested === "my-tasks" || !canRead ? "my-tasks" : "projects";
  const setTab = (next: ProjectsTab) => router.replace(next === "projects" ? pathname : `${pathname}?tab=${next}`, { scroll: false });
  const [projectForm, setProjectForm] = useState<{ project: Project | null } | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [showDone, setShowDone] = useState(false);

  const projectsQuery = useProjects();
  const customers = useCustomers();
  const users = useUsers();
  const myTasks = useQuery({
    queryKey: [...keys.projects, "my-tasks", showDone],
    queryFn: () => apiFetch<MyTask[]>("projects/my-tasks", { cache: "no-store", query: showDone ? { include_done: true } : {} }),
  });

  const customerNames = useMemo(() => new Map((customers.data ?? []).map((row) => [row.id, row.name])), [customers.data]);
  const userNames = useMemo(() => new Map((users.data ?? []).map((row) => [row.id, row.full_name || row.email])), [users.data]);
  const projects = useMemo<ProjectRow[]>(
    () =>
      (projectsQuery.data ?? []).map((row) => ({
        ...row,
        customer_name: row.customer_id ? customerNames.get(row.customer_id) ?? "Customer" : "Internal",
        manager_name: row.manager_id ? userNames.get(row.manager_id) ?? "Assigned" : "—",
        progress: row.task_count ? Math.round((row.completed_task_count / row.task_count) * 100) : 0,
      })),
    [projectsQuery.data, customerNames, userNames],
  );
  const today = todayIso();
  const active = projects.filter((row) => row.status === "active");
  const late = projects.filter((row) => !CLOSED.has(row.status) && row.due_date && row.due_date < today);

  const myTaskColumns = useMemo(
    () =>
      myTaskHelper.columns([
        myTaskHelper.accessor("title", { header: "Task", cell: (info) => <span className="font-medium text-foreground">{info.getValue()}</span> }),
        myTaskHelper.accessor((row) => `${row.project_code} · ${row.project_name}`, { id: "project", header: "Project" }),
        myTaskHelper.accessor((row) => humanize(row.priority), { id: "priority", header: "Priority", cell: (info) => <StatusBadge status={info.getValue()} />, filterFn: "equalsString" }),
        myTaskHelper.accessor((row) => row.due_date ?? "", {
          id: "due_date",
          header: "Due",
          cell: (info) => {
            const value = info.getValue();
            if (!value) return "—";
            const overdue = value < today && info.row.original.status !== "done";
            return <span className={overdue ? "font-medium text-danger" : undefined}>{formatDate(value, "short")}{overdue ? " · overdue" : ""}</span>;
          },
        }),
        myTaskHelper.accessor((row) => taskLabel(row.status), { id: "status", header: "Status", cell: (info) => <StatusBadge status={info.getValue()} />, filterFn: "equalsString" }),
        myTaskHelper.display({ id: "actions", header: () => <span className="sr-only">Update</span>, cell: (info) => <MyTaskActions task={info.row.original} />, meta: { align: "right" } }),
      ]),
    [today],
  );

  return (
    <>
      <PageHeader
        title="Projects"
        description={canRead ? "Plan projects, assign tasks and follow progress." : "Tasks assigned to you across projects."}
        breadcrumbs={[{ label: "Home", href: "/dashboard" }, { label: "Projects" }]}
        actions={can("projects:manage") ? <Button onClick={() => setProjectForm({ project: null })}><Plus aria-hidden /> New project</Button> : null}
      />
      {canRead ? (
        <div className="mb-6 grid gap-4 sm:grid-cols-3">
          <StatCard label="Active projects" value={String(active.length)} icon={FolderKanban} />
          <StatCard label="Past due date" value={String(late.length)} icon={ListTodo} />
          <StatCard label="My open tasks" value={String((myTasks.data ?? []).filter((row) => row.status !== "done").length)} icon={CheckCircle2} />
        </div>
      ) : null}
      <Tabs value={tab} onValueChange={(value) => setTab(value as ProjectsTab)}>
        <TabsList aria-label="Projects">
          {canRead ? <TabsTrigger value="projects">Projects <span className="text-xs text-muted-foreground">{projects.length}</span></TabsTrigger> : null}
          <TabsTrigger value="my-tasks">My tasks</TabsTrigger>
        </TabsList>
        <TabsContent value="projects">
          <DataTable
            label="Projects"
            columns={projectColumns}
            data={projects}
            isLoading={projectsQuery.isPending}
            error={projectsQuery.error}
            onRetry={() => void projectsQuery.refetch()}
            searchPlaceholder="Search projects or customers…"
            filters={[{ columnId: "status", label: "Status", options: PROJECT_STATUSES.map((item) => ({ value: item.label, label: item.label })) }]}
            initialSorting={[{ id: "code", desc: false }]}
            onRowClick={(row) => setSelectedId(row.id)}
            getRowLabel={(row) => row.name}
            toolbarActions={
              <Button variant="outline" size="sm" disabled={!projects.length} onClick={() => downloadCsv("projects", [
                { header: "Code", value: (row: ProjectRow) => row.code },
                { header: "Name", value: (row) => row.name },
                { header: "Customer", value: (row) => row.customer_name },
                { header: "Manager", value: (row) => row.manager_name },
                { header: "Status", value: (row) => humanize(row.status) },
                { header: "Start", value: (row) => row.start_date },
                { header: "Due", value: (row) => row.due_date },
                { header: "Budget", value: (row) => row.budget },
                { header: "Tasks", value: (row) => row.task_count },
                { header: "Done", value: (row) => row.completed_task_count },
              ], projects)}><Download aria-hidden /> Export</Button>
            }
            emptyState={<EmptyState icon={FolderKanban} title="No projects yet" description={can("projects:manage") ? "Create a project to start planning tasks." : undefined} />}
          />
        </TabsContent>
        <TabsContent value="my-tasks">
          <DataTable
            label="My tasks"
            columns={myTaskColumns}
            data={myTasks.data}
            isLoading={myTasks.isPending}
            error={myTasks.error}
            onRetry={() => void myTasks.refetch()}
            searchPlaceholder="Search tasks…"
            filters={[
              { columnId: "status", label: "Status", options: TASK_STATUSES.map((item) => ({ value: item.label, label: item.label })) },
              { columnId: "priority", label: "Priority", options: ["High", "Medium", "Low"].map((value) => ({ value, label: value })) },
            ]}
            initialSorting={[{ id: "due_date", desc: false }]}
            toolbarActions={
              <Button variant="outline" size="sm" onClick={() => setShowDone((value) => !value)} aria-pressed={showDone}>
                {showDone ? "Hide completed" : "Show completed"}
              </Button>
            }
            emptyState={<EmptyState icon={ListTodo} title="No tasks assigned to you" description="Tasks appear here when a project manager assigns them to you." />}
          />
        </TabsContent>
      </Tabs>

      {projectForm ? (
        <ProjectFormDialog
          open
          project={projectForm.project}
          customers={customers.data ?? []}
          users={users.data ?? []}
          onOpenChange={(open) => (open ? undefined : setProjectForm(null))}
          onSaved={(project) => {
            void invalidate(keys.projects);
            toast.success(projectForm.project ? "Project saved" : "Project created", { description: `${project.code} · ${project.name}` });
            setProjectForm(null);
            setSelectedId(project.id);
          }}
        />
      ) : null}
      <ProjectDetail
        project={projects.find((row) => row.id === selectedId) ?? null}
        userName={(id) => userNames.get(id) ?? "Assigned"}
        onClose={() => setSelectedId(null)}
        onEdit={(project) => setProjectForm({ project })}
      />
    </>
  );
}

function MyTaskActions({ task }: { task: MyTask }) {
  const invalidate = useInvalidate();
  const { busy, run } = useAction();
  if (CLOSED.has(task.project_status)) return <span className="text-xs text-muted-foreground">Project closed</span>;

  async function move(status: TaskStatus) {
    const ok = await run(() => apiFetch(`projects/my-tasks/${task.id}/status`, { method: "POST", body: { status } }), {
      success: status === "done" ? "Task completed" : status === "in_progress" ? "Task started" : "Task reopened",
      description: task.title,
      error: "The task could not be updated",
    });
    if (ok) await invalidate(keys.projects);
  }

  return (
    <span className="flex justify-end gap-1">
      {task.status === "todo" ? <Button size="sm" variant="outline" disabled={busy} onClick={() => void move("in_progress")}><Play aria-hidden /> Start</Button> : null}
      {task.status !== "done" ? <Button size="sm" disabled={busy} onClick={() => void move("done")}><CheckCircle2 aria-hidden /> Done</Button> : null}
      {task.status === "done" ? <Button size="sm" variant="outline" disabled={busy} onClick={() => void move("in_progress")}><RotateCcw aria-hidden /> Reopen</Button> : null}
    </span>
  );
}

function ProjectDetail({
  project,
  userName,
  onClose,
  onEdit,
}: {
  project: ProjectRow | null;
  userName: (id: string) => string;
  onClose: () => void;
  onEdit: (project: Project) => void;
}) {
  const { can } = useAuth();
  const invalidate = useInvalidate();
  const users = useUsers();
  const { busy, run } = useAction();
  const [taskForm, setTaskForm] = useState<{ task: ProjectTask | null } | null>(null);
  const [deleting, setDeleting] = useState<ProjectTask | null>(null);
  const tasks = useQuery({
    queryKey: [...keys.projects, project?.id, "tasks"],
    queryFn: () => apiFetch<ProjectTask[]>(`projects/${project?.id}/tasks`, { cache: "no-store" }),
    enabled: Boolean(project),
  });
  const editable = project && !CLOSED.has(project.status) && can("projects:manage");

  async function setStatus(task: ProjectTask, status: TaskStatus) {
    if (!project) return;
    const ok = await run(
      () => apiFetch(`projects/${project.id}/tasks/${task.id}`, {
        method: "PUT",
        body: { title: task.title, description: task.description, status, priority: task.priority, assignee_id: task.assignee_id, due_date: task.due_date },
      }),
      { success: `Task marked ${taskLabel(status).toLowerCase()}`, description: task.title, error: "The task could not be updated" },
    );
    if (ok) await invalidate(keys.projects);
  }

  async function remove() {
    if (!project || !deleting) return;
    const ok = await run(() => apiFetch(`projects/${project.id}/tasks/${deleting.id}`, { method: "DELETE" }), {
      success: "Task deleted",
      description: deleting.title,
      error: "The task could not be deleted",
    });
    if (!ok) throw new Error("not deleted");
    await invalidate(keys.projects);
  }

  return (
    <>
      <DetailPanel
        open={project !== null}
        onOpenChange={(open) => (open ? undefined : onClose())}
        title={project ? `${project.code} · ${project.name}` : "Project"}
        description={project?.customer_name}
        meta={project ? <StatusBadge status={humanize(project.status)} /> : null}
        footer={
          project && can("projects:manage") ? (
            <>
              <Button variant="outline" onClick={() => onEdit(project)}><Pencil aria-hidden /> Edit project</Button>
              {editable ? <Button onClick={() => setTaskForm({ task: null })}><Plus aria-hidden /> Add task</Button> : null}
            </>
          ) : null
        }
      >
        {project ? (
          <>
            <DetailList items={[
              { label: "Customer", value: project.customer_name },
              { label: "Manager", value: project.manager_name },
              { label: "Start", value: project.start_date ? formatDate(project.start_date) : "—" },
              { label: "Due", value: project.due_date ? formatDate(project.due_date) : "—" },
              { label: "Budget", value: project.budget ? formatMoney(project.budget) : "—" },
              { label: "Progress", value: `${project.completed_task_count} of ${project.task_count} tasks done` },
              { label: "Description", value: <span className="whitespace-pre-line">{project.description || "—"}</span> },
            ]} />
            <section className="mt-6">
              <h3 className="mb-2 text-sm font-semibold">Tasks</h3>
              {CLOSED.has(project.status) ? <p className="mb-2 text-xs text-muted-foreground">This project is closed; reopen it to change tasks.</p> : null}
              {tasks.isPending ? <p className="text-sm text-muted-foreground">Loading tasks…</p> : !tasks.data?.length ? (
                <p className="text-sm text-muted-foreground">No tasks yet.</p>
              ) : (
                <ul className="divide-y divide-border rounded-lg border border-border text-sm">
                  {tasks.data.map((task) => (
                    <li key={task.id} className="flex flex-wrap items-center justify-between gap-2 px-3 py-2">
                      <span className="min-w-0">
                        <span className={task.status === "done" ? "block font-medium text-muted-foreground line-through" : "block font-medium"}>{task.title}</span>
                        <span className="text-xs text-muted-foreground">
                          {task.assignee_id ? userName(task.assignee_id) : "Unassigned"}
                          {task.due_date ? ` · due ${formatDate(task.due_date, "short")}` : ""} · {humanize(task.priority)} priority
                        </span>
                      </span>
                      <span className="flex items-center gap-1">
                        <StatusBadge status={taskLabel(task.status)} />
                        {editable ? (
                          <>
                            {task.status !== "done" ? (
                              <Button size="sm" variant="ghost" aria-label={`Mark ${task.title} done`} disabled={busy} onClick={() => void setStatus(task, "done")}><CheckCircle2 aria-hidden /></Button>
                            ) : (
                              <Button size="sm" variant="ghost" aria-label={`Reopen ${task.title}`} disabled={busy} onClick={() => void setStatus(task, "todo")}><RotateCcw aria-hidden /></Button>
                            )}
                            <Button size="sm" variant="ghost" aria-label={`Edit ${task.title}`} onClick={() => setTaskForm({ task })}><Pencil aria-hidden /></Button>
                            <Button size="sm" variant="ghost" className="text-danger" aria-label={`Delete ${task.title}`} onClick={() => setDeleting(task)}><Trash2 aria-hidden /></Button>
                          </>
                        ) : null}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </>
        ) : null}
      </DetailPanel>
      {project && taskForm ? (
        <TaskFormDialog
          open
          projectId={project.id}
          task={taskForm.task}
          users={users.data ?? []}
          onOpenChange={(open) => (open ? undefined : setTaskForm(null))}
          onSaved={(task) => {
            void invalidate(keys.projects);
            toast.success(taskForm.task ? "Task saved" : "Task added", { description: task.title });
            setTaskForm(null);
          }}
        />
      ) : null}
      <ConfirmDialog
        open={deleting !== null}
        onOpenChange={(open) => (open ? undefined : setDeleting(null))}
        title={`Delete “${deleting?.title ?? "task"}”?`}
        description="The task is removed from the project. This cannot be undone."
        confirmLabel="Delete task"
        destructive
        onConfirm={remove}
      />
    </>
  );
}
