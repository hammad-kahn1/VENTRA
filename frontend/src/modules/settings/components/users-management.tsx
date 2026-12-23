"use client";

import { Copy, KeyRound, Pencil, ShieldCheck, UserPlus, UsersRound } from "lucide-react";
import { useMemo, useState } from "react";

import { useAuth } from "@/components/shared/auth-provider";
import { ConfirmDialog } from "@/components/shared/confirm-dialog";
import { DetailList, DetailPanel } from "@/components/shared/detail-panel";
import { EmptyState } from "@/components/shared/empty-state";
import { Field } from "@/components/shared/field";
import { FormDialog } from "@/components/shared/form-dialog";
import { RequirePermission } from "@/components/shared/require-permission";
import { StatusBadge } from "@/components/shared/status-badge";
import { DataTable } from "@/components/tables/data-table";
import { dataTableColumnHelper } from "@/components/tables/table-features";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { toast } from "@/components/ui/sonner";
import { errorMessage, useAction } from "@/hooks/use-action";
import { apiFetch } from "@/lib/api/client";
import { keys, useInvalidate, useRoles, useUsers } from "@/lib/api/resources";
import type { Role, UserAccount } from "@/lib/api/types";
import { formatDate, formatDateTime, humanize } from "@/lib/utils";

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const BASE_ROLE = "user";

const helper = dataTableColumnHelper<UserAccount>();
const columns = helper.columns([
  helper.accessor((row) => row.full_name || "—", { id: "full_name", header: "Name", cell: (info) => <span className="font-medium text-foreground">{info.getValue()}</span> }),
  helper.accessor("email", { header: "Email" }),
  helper.accessor("job_title", { header: "Job title", cell: (info) => info.getValue() || "—" }),
  helper.accessor((row) => row.role_names.filter((name) => name !== BASE_ROLE).map(humanize).join(", ") || "Standard access", { id: "roles", header: "Roles" }),
  helper.accessor((row) => (row.is_active ? "Active" : "Inactive"), { id: "status", header: "Status", cell: (info) => <StatusBadge status={info.getValue()} />, filterFn: "equalsString" }),
  helper.accessor("created_at", { header: "Created", cell: (info) => formatDate(info.getValue(), "short") }),
]);

function RoleChecklist({ roles, selected, onToggle, disabled }: { roles: Role[]; selected: Set<string>; onToggle: (role: Role) => void; disabled?: boolean }) {
  return (
    <fieldset className="grid gap-2 sm:grid-cols-2">
      <legend className="sr-only">Roles</legend>
      {roles.filter((role) => role.name !== BASE_ROLE).map((role) => (
        <label key={role.id} className="flex items-start gap-2 rounded-lg border border-border px-3 py-2 text-sm">
          <input type="checkbox" className="mt-0.5 size-4 accent-primary" checked={selected.has(role.id)} disabled={disabled} onChange={() => onToggle(role)} />
          <span>
            <span className="block font-medium">{humanize(role.name)}</span>
            {role.description ? <span className="block text-xs text-muted-foreground">{role.description}</span> : null}
          </span>
        </label>
      ))}
    </fieldset>
  );
}

export function UsersManagement() {
  const { can } = useAuth();
  const invalidate = useInvalidate();
  const usersQuery = useUsers();
  const rolesQuery = useRoles();
  const [creating, setCreating] = useState(false);
  const [selectedId, setSelectedId] = useState<string | null>(null);

  return (
    <RequirePermission any={["users:read"]}>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-muted-foreground">Every employee signs in with their own account. Roles decide what each account can see and do.</p>
        {can("users:create") ? <Button onClick={() => setCreating(true)}><UserPlus aria-hidden /> Add employee account</Button> : null}
      </div>
      <DataTable
        label="Employee accounts"
        columns={columns}
        data={usersQuery.data}
        isLoading={usersQuery.isPending}
        error={usersQuery.error}
        onRetry={() => void usersQuery.refetch()}
        searchPlaceholder="Search names, emails or roles…"
        filters={[{ columnId: "status", label: "Status", options: ["Active", "Inactive"].map((value) => ({ value, label: value })) }]}
        initialSorting={[{ id: "full_name", desc: false }]}
        onRowClick={(row) => setSelectedId(row.id)}
        getRowLabel={(row) => row.full_name || row.email}
        emptyState={<EmptyState icon={UsersRound} title="No accounts" />}
      />
      {creating ? (
        <CreateUserDialog
          roles={rolesQuery.data ?? []}
          onOpenChange={setCreating}
          onSaved={(account) => {
            void invalidate(keys.users);
            toast.success("Account created", { description: `${account.email} can sign in with the temporary password.` });
            setCreating(false);
            setSelectedId(account.id);
          }}
        />
      ) : null}
      <UserDetail
        account={usersQuery.data?.find((row) => row.id === selectedId) ?? null}
        roles={rolesQuery.data ?? []}
        onClose={() => setSelectedId(null)}
      />
    </RequirePermission>
  );
}

function CreateUserDialog({ roles, onOpenChange, onSaved }: { roles: Role[]; onOpenChange: (open: boolean) => void; onSaved: (account: UserAccount) => void }) {
  const { can } = useAuth();
  const [values, setValues] = useState({ email: "", password: "", full_name: "", job_title: "", phone: "" });
  const [roleIds, setRoleIds] = useState<Set<string>>(new Set());
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const set = (field: keyof typeof values) => (event: React.ChangeEvent<HTMLInputElement>) => setValues((current) => ({ ...current, [field]: event.target.value }));

  async function submit() {
    setError("");
    if (!values.full_name.trim()) return setError("Enter the employee’s full name.");
    if (!EMAIL_PATTERN.test(values.email.trim())) return setError("Enter a valid work email.");
    if (values.password.length < 12) return setError("The temporary password must be at least 12 characters.");
    setSaving(true);
    try {
      const created = await apiFetch<UserAccount>("users", {
        method: "POST",
        body: {
          email: values.email.trim(),
          password: values.password,
          full_name: values.full_name.trim(),
          job_title: values.job_title.trim() || null,
          phone: values.phone.trim() || null,
          ...(roleIds.size ? { role_ids: [...roleIds] } : {}),
        },
      });
      onSaved(created);
    } catch (cause) {
      setError(errorMessage(cause, "The account could not be created."));
    } finally {
      setSaving(false);
    }
  }

  return (
    <FormDialog
      open
      onOpenChange={onOpenChange}
      title="Add employee account"
      description="Share the temporary password privately; the employee should change it after first sign-in."
      submitLabel="Create account"
      submitting={saving}
      error={error}
      onSubmit={submit}
      size="lg"
    >
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Full name" required><Input value={values.full_name} maxLength={200} onChange={set("full_name")} autoFocus /></Field>
        <Field label="Work email" required><Input type="email" autoComplete="off" autoCapitalize="none" spellCheck={false} value={values.email} maxLength={320} onChange={set("email")} /></Field>
        <Field label="Temporary password" required hint="At least 12 characters."><Input type="password" autoComplete="new-password" value={values.password} maxLength={128} onChange={set("password")} /></Field>
        <Field label="Job title"><Input value={values.job_title} maxLength={120} onChange={set("job_title")} /></Field>
        <Field label="Phone"><Input value={values.phone} maxLength={50} onChange={set("phone")} /></Field>
        {can("rbac:manage") && roles.length ? (
          <div className="sm:col-span-2">
            <p className="mb-2 text-sm font-medium">Roles</p>
            <RoleChecklist
              roles={roles}
              selected={roleIds}
              onToggle={(role) => setRoleIds((current) => {
                const next = new Set(current);
                if (next.has(role.id)) next.delete(role.id);
                else next.add(role.id);
                return next;
              })}
            />
            <p className="mt-2 text-xs text-muted-foreground">Every account also gets standard access to its own profile.</p>
          </div>
        ) : null}
      </div>
    </FormDialog>
  );
}

function EditUserDialog({ account, onOpenChange, onSaved }: { account: UserAccount; onOpenChange: (open: boolean) => void; onSaved: () => void }) {
  const [values, setValues] = useState({ full_name: account.full_name ?? "", job_title: account.job_title ?? "", phone: account.phone ?? "" });
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const set = (field: keyof typeof values) => (event: React.ChangeEvent<HTMLInputElement>) => setValues((current) => ({ ...current, [field]: event.target.value }));

  async function submit() {
    setError("");
    if (!values.full_name.trim()) return setError("Enter the employee’s full name.");
    setSaving(true);
    try {
      await apiFetch(`users/${account.id}`, {
        method: "PUT",
        body: { full_name: values.full_name.trim(), job_title: values.job_title.trim() || null, phone: values.phone.trim() || null },
      });
      onSaved();
    } catch (cause) {
      setError(errorMessage(cause, "The account could not be saved."));
    } finally {
      setSaving(false);
    }
  }

  return (
    <FormDialog open onOpenChange={onOpenChange} title={`Edit ${account.email}`} submitLabel="Save" submitting={saving} error={error} onSubmit={submit}>
      <div className="grid gap-4">
        <Field label="Full name" required><Input value={values.full_name} maxLength={200} onChange={set("full_name")} autoFocus /></Field>
        <Field label="Job title"><Input value={values.job_title} maxLength={120} onChange={set("job_title")} /></Field>
        <Field label="Phone"><Input value={values.phone} maxLength={50} onChange={set("phone")} /></Field>
      </div>
    </FormDialog>
  );
}

function ResetLinkDialog({ link, onClose }: { link: { url: string; expires_at: string; email: string } | null; onClose: () => void }) {
  async function copy() {
    if (!link) return;
    try {
      await navigator.clipboard.writeText(link.url);
      toast.success("Link copied");
    } catch {
      toast.error("Copy failed", { description: "Select the link and copy it manually." });
    }
  }
  return (
    <Dialog open={link !== null} onOpenChange={(open) => (open ? undefined : onClose())}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Password reset link</DialogTitle>
          <DialogDescription>
            Send this link to {link?.email} through a channel you trust. It works once, expires {link ? formatDateTime(link.expires_at) : ""}, and is shown only now.
          </DialogDescription>
        </DialogHeader>
        <Input readOnly value={link?.url ?? ""} onFocus={(event) => event.currentTarget.select()} aria-label="Reset link" />
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>Done</Button>
          <Button onClick={() => void copy()}><Copy aria-hidden /> Copy link</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function UserDetail({ account, roles, onClose }: { account: UserAccount | null; roles: Role[]; onClose: () => void }) {
  const { can, user, refreshUser } = useAuth();
  const invalidate = useInvalidate();
  const { busy, run } = useAction();
  const [editing, setEditing] = useState(false);
  const [confirmStatus, setConfirmStatus] = useState(false);
  const [resetLink, setResetLink] = useState<{ url: string; expires_at: string; email: string } | null>(null);
  const roleByName = useMemo(() => new Map(roles.map((role) => [role.name, role])), [roles]);
  const assigned = useMemo(() => new Set((account?.role_names ?? []).map((name) => roleByName.get(name)?.id).filter(Boolean) as string[]), [account, roleByName]);
  const isSelf = account?.id === user?.id;

  async function toggleRole(role: Role) {
    if (!account) return;
    const removing = assigned.has(role.id);
    const ok = await run(
      () => (removing
        ? apiFetch(`users/${account.id}/roles/${role.id}`, { method: "DELETE" })
        : apiFetch(`users/${account.id}/roles`, { method: "POST", body: { role_id: role.id } })),
      {
        success: removing ? `Removed ${humanize(role.name)}` : `Added ${humanize(role.name)}`,
        description: account.email,
        error: removing ? "The role could not be removed" : "The role could not be added",
      },
    );
    if (ok) {
      await invalidate(keys.users);
      if (isSelf) await refreshUser();
    }
  }

  async function changeStatus() {
    if (!account) return;
    const action = account.is_active ? "deactivate" : "activate";
    const ok = await run(() => apiFetch(`users/${account.id}/${action}`, { method: "POST" }), {
      success: account.is_active ? "Account deactivated" : "Account reactivated",
      description: account.email,
      error: `The account could not be ${action}d`,
    });
    if (!ok) throw new Error("not changed");
    await invalidate(keys.users);
  }

  async function createResetLink() {
    if (!account) return;
    let result: { token: string; expires_at: string } | null = null;
    const ok = await run(async () => {
      result = await apiFetch<{ token: string; expires_at: string }>(`users/${account.id}/password-reset-link`, { method: "POST" });
    }, { error: "The reset link could not be created" });
    const issued = result as { token: string; expires_at: string } | null;
    if (ok && issued) {
      // The token travels in the fragment, which browsers never send to servers or in referrers.
      setResetLink({ url: `${window.location.origin}/reset-password#token=${encodeURIComponent(issued.token)}`, expires_at: issued.expires_at, email: account.email });
    }
  }

  return (
    <>
      <DetailPanel
        open={account !== null}
        onOpenChange={(open) => (open ? undefined : onClose())}
        title={account?.full_name || account?.email || "Account"}
        description={account?.full_name ? account.email : undefined}
        meta={account ? <StatusBadge status={account.is_active ? "Active" : "Inactive"} /> : null}
        footer={
          account && can("users:manage") ? (
            <>
              {!isSelf ? (
                <Button variant="outline" className={account.is_active ? "text-danger hover:bg-danger-soft" : undefined} disabled={busy} onClick={() => setConfirmStatus(true)}>
                  {account.is_active ? "Deactivate" : "Reactivate"}
                </Button>
              ) : null}
              {account.is_active && !isSelf ? <Button variant="outline" disabled={busy} onClick={() => void createResetLink()}><KeyRound aria-hidden /> Reset link</Button> : null}
              <Button variant="outline" onClick={() => setEditing(true)}><Pencil aria-hidden /> Edit</Button>
            </>
          ) : null
        }
      >
        {account ? (
          <>
            <DetailList items={[
              { label: "Email", value: account.email },
              { label: "Job title", value: account.job_title || "—" },
              { label: "Phone", value: account.phone || "—" },
              { label: "Created", value: formatDateTime(account.created_at) },
            ]} />
            <section className="mt-6">
              <h3 className="mb-2 flex items-center gap-2 text-sm font-semibold"><ShieldCheck className="size-4 text-muted-foreground" aria-hidden /> Roles</h3>
              {can("rbac:manage") && roles.length ? (
                <>
                  <RoleChecklist roles={roles} selected={assigned} onToggle={(role) => void toggleRole(role)} disabled={busy} />
                  {isSelf ? <p className="mt-2 text-xs text-muted-foreground">VENTRA keeps at least one active administrator; removing your own admin role may be refused.</p> : null}
                </>
              ) : (
                <p className="text-sm text-muted-foreground">{account.role_names.filter((name) => name !== BASE_ROLE).map(humanize).join(", ") || "Standard access only"}</p>
              )}
            </section>
          </>
        ) : null}
      </DetailPanel>
      {account && editing ? (
        <EditUserDialog
          account={account}
          onOpenChange={setEditing}
          onSaved={() => {
            void invalidate(keys.users);
            if (isSelf) void refreshUser();
            toast.success("Account saved", { description: account.email });
            setEditing(false);
          }}
        />
      ) : null}
      <ConfirmDialog
        open={confirmStatus}
        onOpenChange={setConfirmStatus}
        title={account?.is_active ? `Deactivate ${account?.email}?` : `Reactivate ${account?.email}?`}
        description={
          account?.is_active
            ? "They are signed out everywhere and cannot sign in until reactivated. Their records and history are kept."
            : "They can sign in again with their existing password and roles."
        }
        confirmLabel={account?.is_active ? "Deactivate account" : "Reactivate account"}
        destructive={account?.is_active}
        onConfirm={changeStatus}
      />
      <ResetLinkDialog link={resetLink} onClose={() => setResetLink(null)} />
    </>
  );
}

