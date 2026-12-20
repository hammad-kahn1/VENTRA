"use client";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useAuth } from "@/components/shared/auth-provider";

export function ProfileForm() {
  const { user } = useAuth();
  return (
    <Card>
      <CardHeader>
        <div>
          <CardTitle>My account</CardTitle>
          <CardDescription>Account details returned by VENTRA authentication.</CardDescription>
        </div>
      </CardHeader>
      <CardContent className="grid gap-4 sm:grid-cols-2">
        <div>
          <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">Work email</p>
          <p className="mt-1 text-sm font-medium">{user?.email ?? "—"}</p>
        </div>
        <div>
          <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">Account status</p>
          <p className="mt-1 text-sm font-medium">{user?.is_active ? "Active" : "Inactive"}</p>
        </div>
        <p className="text-xs text-muted-foreground sm:col-span-2">Contact your company administrator if you need to change your account email.</p>
      </CardContent>
    </Card>
  );
}
