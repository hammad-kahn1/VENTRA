"use client";

import { Bell, Building2, ShieldCheck, UserRound } from "lucide-react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";

import { PageHeader } from "@/components/layout/page-header";
import { Tabs } from "@/components/navigation/tabs";
import { Card } from "@/components/ui/card";

import { CompanyProfileForm } from "./company-profile-form";
import { NotificationPreferencesForm } from "./notification-preferences-form";
import { ProfileForm } from "./profile-form";
import { UsersManagement } from "./users-management";

const TABS = ["company", "profile", "users", "notifications"] as const;
type SettingsTab = (typeof TABS)[number];

export function SettingsView() {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const requested = searchParams.get("tab");
  const tab: SettingsTab = TABS.includes(requested as SettingsTab) ? (requested as SettingsTab) : "company";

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
        description="Company profile, employee accounts, roles and notification preferences."
        breadcrumbs={[{ label: "Home", href: "/dashboard" }, { label: "Settings" }]}
      />
      <Tabs
        label="Settings sections"
        value={tab}
        onValueChange={changeTab}
        items={[
          { value: "company", label: "Company", icon: Building2, content: <CompanyProfileForm /> },
          { value: "profile", label: "My profile", icon: UserRound, content: <ProfileForm /> },
          {
            value: "users",
            label: "Users & roles",
            icon: ShieldCheck,
            content: <Card><UsersManagement /></Card>,
          },
          {
            value: "notifications",
            label: "Notifications",
            icon: Bell,
            content: <NotificationPreferencesForm />,
          },
        ]}
      />
    </>
  );
}
