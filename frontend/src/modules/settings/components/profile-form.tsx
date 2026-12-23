"use client";

import { useState } from "react";

import { useAuth } from "@/components/shared/auth-provider";
import { Field } from "@/components/shared/field";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { toast } from "@/components/ui/sonner";
import { errorMessage } from "@/hooks/use-action";
import { apiFetch } from "@/lib/api/client";
import { humanize } from "@/lib/utils";

export function ProfileForm() {
  return (
    <div className="grid gap-6 xl:grid-cols-2">
      <ProfileDetails />
      <PasswordChange />
    </div>
  );
}

function ProfileDetails() {
  const { user, refreshUser } = useAuth();
  const [fullName, setFullName] = useState(user?.full_name ?? "");
  const [phone, setPhone] = useState(user?.phone ?? "");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const dirty = fullName.trim() !== (user?.full_name ?? "") || phone.trim() !== (user?.phone ?? "");

  async function save(event: React.FormEvent) {
    event.preventDefault();
    setError("");
    if (!fullName.trim()) return setError("Enter your full name.");
    setSaving(true);
    try {
      await apiFetch("auth/me", { method: "PUT", body: { full_name: fullName.trim(), phone: phone.trim() || null } });
      await refreshUser();
      toast.success("Profile saved");
    } catch (cause) {
      setError(errorMessage(cause, "Your profile could not be saved."));
    } finally {
      setSaving(false);
    }
  }

  return (
    <Card>
      <form onSubmit={save} noValidate>
        <CardHeader>
          <div>
            <CardTitle>My profile</CardTitle>
            <CardDescription>Your name appears on records you create and in notifications.</CardDescription>
          </div>
        </CardHeader>
        <CardContent className="grid gap-4 sm:grid-cols-2">
          <Field label="Full name" required>
            <Input value={fullName} maxLength={200} autoComplete="name" onChange={(event) => setFullName(event.target.value)} />
          </Field>
          <Field label="Phone">
            <Input value={phone} maxLength={50} autoComplete="tel" onChange={(event) => setPhone(event.target.value)} />
          </Field>
          <div>
            <p className="text-sm font-medium">Work email</p>
            <p className="mt-1.5 text-sm text-muted-foreground">{user?.email ?? "—"}</p>
          </div>
          <div>
            <p className="text-sm font-medium">Job title</p>
            <p className="mt-1.5 text-sm text-muted-foreground">{user?.job_title || "—"}</p>
          </div>
          <div className="sm:col-span-2">
            <p className="text-sm font-medium">Roles</p>
            <p className="mt-1.5 text-sm text-muted-foreground">{user?.role_names.length ? user.role_names.map(humanize).join(", ") : "—"}</p>
          </div>
          <p className="text-xs text-muted-foreground sm:col-span-2">Your administrator manages your email, job title and roles.</p>
          {error ? <p role="alert" className="text-sm text-danger sm:col-span-2">{error}</p> : null}
        </CardContent>
        <CardFooter className="justify-end">
          <Button type="submit" loading={saving} disabled={!dirty}>Save profile</Button>
        </CardFooter>
      </form>
    </Card>
  );
}

function PasswordChange() {
  const { signOut } = useAuth();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  async function change(event: React.FormEvent) {
    event.preventDefault();
    setError("");
    if (!current) return setError("Enter your current password.");
    if (next.length < 12) return setError("The new password must be at least 12 characters.");
    if (next !== confirm) return setError("The new passwords do not match.");
    if (next === current) return setError("The new password must differ from the current one.");
    setSaving(true);
    try {
      await apiFetch("auth/change-password", { method: "POST", body: { current_password: current, new_password: next } });
      toast.success("Password changed", { description: "Sign in again with your new password." });
      // The server has revoked every session for this account, this one included.
      await signOut().catch(() => undefined);
    } catch (cause) {
      setError(errorMessage(cause, "Your password could not be changed."));
      setSaving(false);
    }
  }

  return (
    <Card>
      <form onSubmit={change} noValidate>
        <CardHeader>
          <div>
            <CardTitle>Change password</CardTitle>
            <CardDescription>You will be signed out on every device and asked to sign in again.</CardDescription>
          </div>
        </CardHeader>
        <CardContent className="grid gap-4">
          <Field label="Current password" required>
            <Input type="password" value={current} autoComplete="current-password" maxLength={128} onChange={(event) => setCurrent(event.target.value)} />
          </Field>
          <Field label="New password" required hint="At least 12 characters.">
            <Input type="password" value={next} autoComplete="new-password" maxLength={128} onChange={(event) => setNext(event.target.value)} />
          </Field>
          <Field label="Confirm new password" required>
            <Input type="password" value={confirm} autoComplete="new-password" maxLength={128} onChange={(event) => setConfirm(event.target.value)} />
          </Field>
          {error ? <p role="alert" className="text-sm text-danger">{error}</p> : null}
        </CardContent>
        <CardFooter className="justify-end">
          <Button type="submit" loading={saving} disabled={!current || !next || !confirm}>Change password</Button>
        </CardFooter>
      </form>
    </Card>
  );
}
