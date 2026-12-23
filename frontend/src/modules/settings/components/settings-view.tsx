"use client";

import { Bell, Building2, History, KeyRound, UserRound, UsersRound } from "lucide-react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";

import { PageHeader } from "@/components/layout/page-header";
import { Tabs, type TabItem } from "@/components/navigation/tabs";
import { useAuth } from "@/components/shared/auth-provider";

import { AuditLog } from "./audit-log";
import { CompanyProfileForm } from "./company-profile-form";
import { NotificationPreferencesForm } from "./notification-preferences-form";
import { ProfileForm } from "./profile-form";
import { RolesManagement } from "./roles-management";
import { UsersManagement } from "./users-management";

type SettingsTab = "company" | "profile" | "users" | "roles" | "notifications" | "audit";

export function SettingsView() {
  const { can } = useAuth();
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();

  const items: (TabItem & { value: SettingsTab; visible: boolean })[] = [
    { value: "company", label: "Company", icon: Building2, content: <CompanyProfileForm />, visible: true },
    { value: "profile", label: "My profile", icon: UserRound, content: <ProfileForm />, visible: true },
    { value: "users", label: "Employee accounts", icon: UsersRound, content: <UsersManagement />, visible: can("users:read") },
    { value: "roles", label: "Roles & permissions", icon: KeyRound, content: <RolesManagement />, visible: can("rbac:manage") },
    { value: "notifications", label: "Notifications", icon: Bell, content: <NotificationPreferencesForm />, visible: true },
    { value: "audit", label: "Audit log", icon: History, content: <AuditLog />, visible: can("audit_logs:read") },
  ];
  const visible: TabItem[] = items.filter((item) => item.visible);
  const requested = searchParams.get("tab");
  const tab = visible.find((item) => item.value === requested)?.value ?? "company";

  function changeTab(next: string) {
    const params = new URLSearchParams(searchParams);
    if (next === "company") params.delete("tab");
    else params.set("tab", next);
    const query = params.toString();
    router.replace(query ? `${pathname}?${query}` : pathname, { scroll: false });
  }

  return (
    <>
      <PageHeader
        title="Settings"
        description="Company profile, your account, employee access and the audit trail."
        breadcrumbs={[{ label: "Home", href: "/dashboard" }, { label: "Settings" }]}
      />
      <Tabs
        label="Settings sections"
        value={tab}
        onValueChange={changeTab}
        items={visible}
      />
    </>
  );
}
