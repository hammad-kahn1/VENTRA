"use client";

import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { ApiError, apiFetch } from "@/lib/api/client";
import { useAuth } from "@/components/shared/auth-provider";

interface UserAccount {
  id: string;
  email: string;
  is_active: boolean;
  created_at: string;
}

interface Role {
  id: string;
  name: string;
  description: string | null;
}

interface UserRoles {
  role_names: string[];
}

interface ManagedUser extends UserAccount {
  role_names: string[];
}

export function UsersManagement() {
  const { user: currentUser } = useAuth();
  const [users, setUsers] = useState<ManagedUser[]>([]);
  const [roles, setRoles] = useState<Role[]>([]);
  const [roleId, setRoleId] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [canManage, setCanManage] = useState(true);

  async function fetchData() {
      const [accountRows, roleRows] = await Promise.all([
        apiFetch<UserAccount[]>("users?limit=100", { cache: "no-store" }),
        apiFetch<Role[]>("roles", { cache: "no-store" }),
      ]);
      const accountRowsWithRoles = await Promise.all(
        accountRows.map(async (account) => {
          const assignments = await apiFetch<UserRoles>(`users/${account.id}/roles`, { cache: "no-store" });
          return { ...account, role_names: assignments.role_names };
        }),
      );
      return { users: accountRowsWithRoles, roles: roleRows };
  }

  function applyData(data: { users: ManagedUser[]; roles: Role[] }) {
    setUsers(data.users);
    setRoles(data.roles);
    setRoleId((selected) => selected || data.roles.find((role) => role.name === "user")?.id || "");
    setCanManage(true);
  }

  useEffect(() => {
    let active = true;
    void fetchData()
      .then((data) => {
        if (active) applyData(data);
      })
      .catch((cause: unknown) => {
        if (!active) return;
        if (cause instanceof ApiError && cause.status === 403) setCanManage(false);
        else setError(cause instanceof ApiError ? cause.message : "User accounts could not be loaded.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  async function load() {
    setLoading(true);
    setError("");
    try {
      applyData(await fetchData());
    } catch (cause) {
      if (cause instanceof ApiError && cause.status === 403) setCanManage(false);
      else setError(cause instanceof ApiError ? cause.message : "User accounts could not be loaded.");
    } finally {
      setLoading(false);
    }
  }

  async function createAccount(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSubmitting(true);
    setError("");
    try {
      const created = await apiFetch<UserAccount>("users", {
        method: "POST",
        body: { email, password },
      });
      const standardRole = roles.find((role) => role.name === "user");
      if (roleId && roleId !== standardRole?.id) {
        try {
          await apiFetch(`users/${created.id}/roles`, {
            method: "POST",
            body: { role_id: roleId },
          });
        } catch {
          setEmail("");
          setPassword("");
          await load();
          setError(`Account ${created.email} was created with standard user access. The selected role could not be assigned.`);
          return;
        }
      }
      setEmail("");
      setPassword("");
      await load();
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : "The account could not be created.");
    } finally {
      setSubmitting(false);
    }
  }

  async function changeStatus(account: ManagedUser) {
    setError("");
    try {
      await apiFetch(`users/${account.id}/${account.is_active ? "deactivate" : "activate"}`, { method: "POST" });
      await load();
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : "The account status could not be changed.");
    }
  }

  if (loading) return <p className="px-5 py-8 text-sm text-muted-foreground" role="status">Loading employee accounts…</p>;
  if (!canManage) {
    return (
      <div className="px-5 py-6">
        <h3 className="text-sm font-semibold">Administrator access required</h3>
        <p className="mt-1 text-sm text-muted-foreground">Your account does not have permission to manage users and roles.</p>
      </div>
    );
  }

  return (
    <div className="space-y-6 p-5">
      <section aria-labelledby="create-user-heading" className="rounded-lg border border-border bg-background p-4 sm:p-5">
        <h3 id="create-user-heading" className="text-sm font-semibold">Create an employee account</h3>
        <p className="mt-1 text-sm text-muted-foreground">The employee can sign in with this email and temporary password.</p>
        <form onSubmit={createAccount} className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-[1.2fr_1fr_1fr_auto] lg:items-end">
          <div className="space-y-1.5">
            <label htmlFor="employee-email" className="text-sm font-medium">Work email</label>
            <Input id="employee-email" type="email" autoComplete="off" autoCapitalize="none" spellCheck={false} maxLength={320} value={email} onChange={(event) => setEmail(event.target.value)} required />
          </div>
          <div className="space-y-1.5">
            <label htmlFor="employee-password" className="text-sm font-medium">Temporary password</label>
            <Input id="employee-password" type="password" autoComplete="new-password" minLength={12} maxLength={128} value={password} onChange={(event) => setPassword(event.target.value)} required />
          </div>
          <div className="space-y-1.5">
            <label htmlFor="employee-role" className="text-sm font-medium">Existing role</label>
            <select id="employee-role" value={roleId} onChange={(event) => setRoleId(event.target.value)} required className="h-9 w-full rounded-md border border-input bg-card px-3 text-sm focus-visible:outline-2 focus-visible:outline-ring">
              {roles.map((role) => <option key={role.id} value={role.id}>{role.name}</option>)}
            </select>
          </div>
          <Button type="submit" loading={submitting} disabled={!roleId}>Create account</Button>
        </form>
        <p className="mt-3 text-xs text-muted-foreground">New accounts start with standard user access. A selected existing role is added using VENTRA’s RBAC permissions.</p>
      </section>

      {error ? <p role="alert" className="rounded-md border border-danger/30 bg-danger-soft px-3 py-2 text-sm text-danger">{error}</p> : null}

      <section aria-labelledby="employee-list-heading">
        <div className="mb-3 flex items-center justify-between gap-3">
          <div>
            <h3 id="employee-list-heading" className="text-sm font-semibold">Employee accounts</h3>
            <p className="mt-1 text-xs text-muted-foreground">Roles and account access are enforced by the VENTRA API.</p>
          </div>
          <Button variant="outline" size="sm" onClick={() => void load()}>Refresh</Button>
        </div>
        <ul className="divide-y divide-border rounded-lg border border-border">
          {users.map((account) => (
            <li key={account.id} className="flex flex-col gap-3 px-4 py-4 sm:flex-row sm:items-center sm:justify-between">
              <div className="min-w-0">
                <p className="truncate text-sm font-medium">{account.email}</p>
                <p className="mt-1 text-xs text-muted-foreground">
                  {account.role_names.length ? account.role_names.join(", ") : "No role assigned"}
                  <span aria-hidden> · </span>
                  {account.is_active ? "Active" : "Inactive"}
                </p>
              </div>
              <Button
                variant={account.is_active ? "outline" : "secondary"}
                size="sm"
                disabled={account.id === currentUser?.id}
                title={account.id === currentUser?.id ? "You cannot change your own status here." : undefined}
                onClick={() => void changeStatus(account)}
              >
                {account.is_active ? "Deactivate" : "Reactivate"}
              </Button>
            </li>
          ))}
          {!users.length ? <li className="px-4 py-8 text-center text-sm text-muted-foreground">No employee accounts found.</li> : null}
        </ul>
      </section>
    </div>
  );
}
