"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ArrowRight, Building2, ShieldCheck, UsersRound } from "lucide-react";

import { PageHeader } from "@/components/layout/page-header";
import { useAuth } from "@/components/shared/auth-provider";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ApiError, apiFetch } from "@/lib/api/client";

interface CompanySummary {
  company_name: string;
}

export function DashboardWelcome() {
  const { user } = useAuth();
  const [companyName, setCompanyName] = useState("");
  const [companyError, setCompanyError] = useState("");

  useEffect(() => {
    let active = true;
    void apiFetch<CompanySummary>("company-profile", { cache: "no-store" })
      .then((company) => {
        if (active) setCompanyName(company.company_name);
      })
      .catch((error: unknown) => {
        if (active) setCompanyError(error instanceof ApiError ? error.message : "Company details could not be loaded.");
      });
    return () => {
      active = false;
    };
  }, []);

  return (
    <>
      <PageHeader
        title="Dashboard"
        description="Your VENTRA account is ready. Company activity and ERP modules will appear here as they are connected."
        breadcrumbs={[{ label: "Home", href: "/dashboard" }, { label: "Dashboard" }]}
      />
      <Card className="max-w-3xl">
        <CardHeader>
          <span className="flex size-11 items-center justify-center rounded-lg bg-secondary text-primary">
            <Building2 className="size-5" aria-hidden />
          </span>
          <div className="mt-4">
            <CardTitle className="text-lg">Welcome to VENTRA{companyName ? `, ${companyName}` : ""}</CardTitle>
            <CardDescription>
              Signed in as {user?.email ?? "your account"}. Your company has a single shared workspace with access controlled by existing roles.
            </CardDescription>
          </div>
        </CardHeader>
        <CardContent>
          {companyError ? <p role="status" className="mb-4 text-sm text-muted-foreground">{companyError}</p> : null}
          <div className="grid gap-3 sm:grid-cols-2">
            <Button asChild variant="outline" className="h-auto justify-between py-3">
              <Link href="/settings">
                <span className="flex items-center gap-3 text-left">
                  <Building2 aria-hidden />
                  <span><span className="block text-sm font-medium">Company settings</span><span className="mt-0.5 block text-xs font-normal text-muted-foreground">Review your company profile</span></span>
                </span>
                <ArrowRight aria-hidden />
              </Link>
            </Button>
            <Button asChild variant="outline" className="h-auto justify-between py-3">
              <Link href="/settings?tab=users">
                <span className="flex items-center gap-3 text-left">
                  <UsersRound aria-hidden />
                  <span><span className="block text-sm font-medium">Users and roles</span><span className="mt-0.5 block text-xs font-normal text-muted-foreground">Manage employee accounts</span></span>
                </span>
                <ShieldCheck aria-hidden />
              </Link>
            </Button>
          </div>
        </CardContent>
      </Card>
    </>
  );
}
