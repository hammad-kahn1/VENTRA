"use client";

import { useQuery } from "@tanstack/react-query";
import { Pencil, Plus, ShieldCheck } from "lucide-react";
import { useMemo, useState } from "react";

import { useAuth } from "@/components/shared/auth-provider";
import { EmptyState } from "@/components/shared/empty-state";
import { ErrorState } from "@/components/shared/error-state";
import { Field } from "@/components/shared/field";
import { FormDialog } from "@/components/shared/form-dialog";
import { RequirePermission } from "@/components/shared/require-permission";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { toast } from "@/components/ui/sonner";
import { errorMessage, useAction } from "@/hooks/use-action";
import { apiFetch } from "@/lib/api/client";
import { keys, useInvalidate, useRoles } from "@/lib/api/resources";
import type { PermissionDefinition, Role } from "@/lib/api/types";
import { cn, humanize } from "@/lib/utils";

const ADMIN_ROLE = "admin";
const BASE_ROLE = "user";

/** "purchase_orders:approve" → module "purchase_orders"; "reports:sales:read" → "reports". */
const moduleOf = (code: string) => code.split(":")[0];

function RoleDialog({ role, onOpenChange, onSaved }: { role: Role | null; onOpenChange: (open: boolean) => void; onSaved: (role: Role) => void }) {
  const [name, setName] = useState(role?.name ?? "");
  const [description, setDescription] = useState(role?.description ?? "");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  async function submit() {
    setError("");
    const cleaned = name.trim();
    if (!cleaned || /\s/.test(cleaned)) return setError("Use a single word without spaces, e.g. warehouse_lead.");
    if (["admin", BASE_ROLE].includes(cleaned.toLowerCase())) return setError("That role name is reserved.");
    setSaving(true);
    try {
      const saved = await apiFetch<Role>(role ? `roles/${role.id}` : "roles", {
        method: role ? "PUT" : "POST",
        body: { name: cleaned, description: description.trim() || null },
      });
      onSaved(saved);
    } catch (cause) {
      setError(errorMessage(cause, "The role could not be saved."));
    } finally {
      setSaving(false);
    }
  }

  return (
    <FormDialog
      open
      onOpenChange={onOpenChange}
      title={role ? `Edit ${humanize(role.name)}` : "New role"}
      description={role ? undefined : "Start empty, then switch on the permissions the role needs."}
      submitLabel={role ? "Save role" : "Create role"}
      submitting={saving}
      error={error}
      onSubmit={submit}
    >
      <div className="grid gap-4">
        <Field label="Name" required hint="One word, e.g. warehouse_lead.">
          <Input value={name} maxLength={64} onChange={(event) => setName(event.target.value)} autoFocus />
        </Field>
        <Field label="Description">
          <Input value={description} maxLength={255} onChange={(event) => setDescription(event.target.value)} />
        </Field>
      </div>
    </FormDialog>
  );
}

export function RolesManagement() {
  const { refreshUser } = useAuth();
  const invalidate = useInvalidate();
  const rolesQuery = useRoles();
  const permissionsQuery = useQuery({
    queryKey: ["permissions"],
    queryFn: () => apiFetch<PermissionDefinition[]>("permissions", { cache: "no-store" }),
  });
  const { busy, run } = useAction();
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [dialog, setDialog] = useState<{ role: Role | null } | null>(null);
  const roles = rolesQuery.data ?? [];
  const selected = roles.find((role) => role.id === selectedId) ?? roles.find((role) => role.name !== ADMIN_ROLE) ?? roles[0] ?? null;
  const groups = useMemo(() => {
    const map = new Map<string, PermissionDefinition[]>();
    for (const permission of permissionsQuery.data ?? []) {
      const key = moduleOf(permission.code);
      map.set(key, [...(map.get(key) ?? []), permission]);
    }
    return [...map.entries()].sort(([a], [b]) => a.localeCompare(b));
  }, [permissionsQuery.data]);
  const granted = new Set(selected?.permission_codes ?? []);
  const locked = selected?.name === ADMIN_ROLE;

  async function toggle(code: string) {
    if (!selected) return;
    const revoking = granted.has(code);
    const ok = await run(
      () => apiFetch(`roles/${selected.id}/permissions`, { method: revoking ? "DELETE" : "POST", body: { permission_code: code } }),
      {
        success: revoking ? "Permission removed" : "Permission granted",
        description: `${code} · ${humanize(selected.name)}`,
        error: revoking ? "The permission could not be removed" : "The permission could not be granted",
      },
    );
    if (ok) {
      await invalidate(keys.roles, keys.users);
      // The viewer's own access may have changed.
      await refreshUser();
    }
  }

  if (rolesQuery.error || permissionsQuery.error) {
    return <ErrorState error={rolesQuery.error ?? permissionsQuery.error} onRetry={() => void Promise.all([rolesQuery.refetch(), permissionsQuery.refetch()])} />;
  }

  return (
    <RequirePermission any={["rbac:manage"]}>
      <div className="grid gap-6 lg:grid-cols-[260px_1fr]">
        <aside>
          <div className="mb-3 flex items-center justify-between gap-2">
            <h2 className="text-sm font-semibold">Roles</h2>
            <Button size="sm" variant="outline" onClick={() => setDialog({ role: null })}><Plus aria-hidden /> New role</Button>
          </div>
          {rolesQuery.isPending ? <p className="text-sm text-muted-foreground">Loading roles…</p> : (
            <ul className="space-y-1" role="listbox" aria-label="Roles">
              {roles.map((role) => (
                <li key={role.id}>
                  <button
                    type="button"
                    role="option"
                    aria-selected={selected?.id === role.id}
                    onClick={() => setSelectedId(role.id)}
                    className={cn(
                      "w-full rounded-lg px-3 py-2 text-left text-sm transition-colors hover:bg-muted focus-visible:outline-2 focus-visible:outline-ring",
                      selected?.id === role.id && "bg-secondary font-medium text-primary",
                    )}
                  >
                    <span className="block">{humanize(role.name)}</span>
                    <span className="block text-xs text-muted-foreground">{role.permission_codes.length} permissions</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </aside>
        <section aria-live="polite">
          {!selected ? (
            <EmptyState icon={ShieldCheck} title="No roles" />
          ) : (
            <>
              <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
                <div>
                  <h2 className="text-base font-semibold">{humanize(selected.name)}</h2>
                  <p className="text-sm text-muted-foreground">{selected.description || "No description."}</p>
                  {locked ? <p className="mt-1 text-xs text-muted-foreground">The administrator role always keeps role management, so it cannot lock itself out.</p> : null}
                  {selected.name === BASE_ROLE ? <p className="mt-1 text-xs text-muted-foreground">Every account has this role. Permissions granted here apply to everyone.</p> : null}
                </div>
                {!locked && selected.name !== BASE_ROLE ? <Button size="sm" variant="outline" onClick={() => setDialog({ role: selected })}><Pencil aria-hidden /> Edit</Button> : null}
              </div>
              {permissionsQuery.isPending ? <p className="text-sm text-muted-foreground">Loading permissions…</p> : (
                <div className="grid gap-4 md:grid-cols-2">
                  {groups.map(([group, permissions]) => (
                    <fieldset key={group} className="rounded-lg border border-border p-3">
                      <legend className="px-1 text-sm font-semibold">{humanize(group)}</legend>
                      <ul className="space-y-1.5">
                        {permissions.map((permission) => {
                          const reserved = permission.code === "rbac:manage" && selected.name !== ADMIN_ROLE;
                          const fixed = locked && permission.code === "rbac:manage";
                          return (
                            <li key={permission.code}>
                              <label className={cn("flex items-start gap-2 text-sm", (reserved || fixed) && "opacity-60")}>
                                <input
                                  type="checkbox"
                                  className="mt-0.5 size-4 accent-primary"
                                  checked={granted.has(permission.code)}
                                  disabled={busy || reserved || fixed}
                                  onChange={() => void toggle(permission.code)}
                                />
                                <span>
                                  <span className="block font-mono text-xs">{permission.code}</span>
                                  {permission.description ? <span className="block text-xs text-muted-foreground">{permission.description}</span> : null}
                                  {reserved ? <span className="block text-xs text-muted-foreground">Reserved for administrators.</span> : null}
                                </span>
                              </label>
                            </li>
                          );
                        })}
                      </ul>
                    </fieldset>
                  ))}
                </div>
              )}
            </>
          )}
        </section>
      </div>
      {dialog ? (
        <RoleDialog
          role={dialog.role}
          onOpenChange={(open) => (open ? undefined : setDialog(null))}
          onSaved={(role) => {
            void invalidate(keys.roles, keys.users);
            toast.success(dialog.role ? "Role saved" : "Role created", { description: humanize(role.name) });
            setDialog(null);
            setSelectedId(role.id);
          }}
        />
      ) : null}
    </RequirePermission>
  );
}
