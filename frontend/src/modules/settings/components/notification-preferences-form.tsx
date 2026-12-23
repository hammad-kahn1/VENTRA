"use client";

import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import { toast } from "@/components/ui/sonner";
import { ApiError, apiFetch } from "@/lib/api/client";

interface Preferences {
  email_enabled: boolean;
  in_app_enabled: boolean;
  updated_at: string | null;
}

const DEFAULT_PREFERENCES: Preferences = {
  email_enabled: false,
  in_app_enabled: true,
  updated_at: null,
};

export function NotificationPreferencesForm() {
  const [preferences, setPreferences] = useState(DEFAULT_PREFERENCES);
  const [savedPreferences, setSavedPreferences] = useState(DEFAULT_PREFERENCES);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    void apiFetch<Preferences>("notifications/preferences", { cache: "no-store" })
      .then((result) => {
        if (!active) return;
        setPreferences(result);
        setSavedPreferences(result);
      })
      .catch((cause: unknown) => {
        if (active) setError(cause instanceof ApiError ? cause.message : "Notification preferences could not be loaded.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const isDirty =
    preferences.email_enabled !== savedPreferences.email_enabled ||
    preferences.in_app_enabled !== savedPreferences.in_app_enabled;

  async function save() {
    setSaving(true);
    setError("");
    try {
      const result = await apiFetch<Preferences>("notifications/preferences", {
        method: "PUT",
        body: {
          email_enabled: preferences.email_enabled,
          in_app_enabled: preferences.in_app_enabled,
        },
      });
      setPreferences(result);
      setSavedPreferences(result);
      toast.success("Notification preferences saved");
    } catch (cause) {
      const message = cause instanceof ApiError ? cause.message : "Notification preferences could not be saved.";
      setError(message);
      toast.error(message);
    } finally {
      setSaving(false);
    }
  }

  return (
    <Card>
      <CardHeader>
        <div>
          <CardTitle>Notification preferences</CardTitle>
          <CardDescription>Choose the notification channels for your VENTRA account.</CardDescription>
        </div>
      </CardHeader>
      <CardContent className="space-y-4">
        {loading ? <p className="text-sm text-muted-foreground" role="status">Loading preferences…</p> : null}
        {!loading && error ? <p className="text-sm text-danger" role="alert">{error}</p> : null}
        <label className="flex cursor-pointer items-start gap-3 rounded-lg border border-border bg-background p-4">
          <input
            type="checkbox"
            className="mt-0.5 size-4 accent-primary"
            checked={preferences.email_enabled}
            disabled={loading || !!error}
            onChange={(event) => setPreferences((current) => ({ ...current, email_enabled: event.target.checked }))}
          />
          <span>
            <span className="block text-sm font-medium">Email notifications</span>
            <span className="mt-1 block text-xs leading-5 text-muted-foreground">Saved for later: this installation has no email service connected, so no emails are sent.</span>
          </span>
        </label>
        <label className="flex cursor-pointer items-start gap-3 rounded-lg border border-border bg-background p-4">
          <input
            type="checkbox"
            className="mt-0.5 size-4 accent-primary"
            checked={preferences.in_app_enabled}
            disabled={loading || !!error}
            onChange={(event) => setPreferences((current) => ({ ...current, in_app_enabled: event.target.checked }))}
          />
          <span>
            <span className="block text-sm font-medium">In-app notifications</span>
            <span className="mt-1 block text-xs leading-5 text-muted-foreground">Show alerts in the bell menu: low stock, approvals, receipts, payments, leave and task assignments relevant to your role.</span>
          </span>
        </label>
        <p className="text-xs leading-5 text-muted-foreground">Your choices are saved to your account. In-app alerts take effect immediately; turning them off stops new alerts for you.</p>
      </CardContent>
      <CardFooter className="justify-end">
        <Button type="button" loading={saving} disabled={loading || !!error || !isDirty} onClick={() => void save()}>
          Save preferences
        </Button>
      </CardFooter>
    </Card>
  );
}
