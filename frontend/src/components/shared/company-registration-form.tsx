"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { ApiError, apiFetch } from "@/lib/api/client";

import { useAuth } from "./auth-provider";

interface SetupStatus {
  setup_required: boolean;
  company_profile_configured: boolean;
}

interface InitialSetupResponse {
  access_token: string;
  expires_in: number;
}

function Field({
  id,
  label,
  className,
  children,
}: {
  id: string;
  label: string;
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <div className={className}>
      <label htmlFor={id} className="mb-1.5 block text-sm font-medium">{label}</label>
      {children}
    </div>
  );
}

const inputClass = "bg-background";

export function CompanyRegistrationForm() {
  const router = useRouter();
  const { user, isLoading, establishSession } = useAuth();
  const [setupRequired, setSetupRequired] = useState<boolean | null>(null);
  const [companyConfigured, setCompanyConfigured] = useState<boolean | null>(null);
  const [statusError, setStatusError] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [statusAttempt, setStatusAttempt] = useState(0);

  useEffect(() => {
    if (!isLoading && user) router.replace("/dashboard");
  }, [isLoading, router, user]);

  useEffect(() => {
    let active = true;
    void apiFetch<SetupStatus>("auth/setup-status", { cache: "no-store" })
      .then((status) => {
        if (!active) return;
        setSetupRequired(status.setup_required);
        setCompanyConfigured(status.company_profile_configured);
        setStatusError("");
      })
      .catch((cause: unknown) => {
        if (!active) return;
        setStatusError(
          cause instanceof ApiError && cause.status === 0
            ? "VENTRA can’t reach its API. Start the backend and check NEXT_PUBLIC_API_BASE_URL, then try again."
            : "VENTRA couldn’t check company setup. Check the API and try again.",
        );
      });
    return () => {
      active = false;
    };
  }, [statusAttempt]);

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    const form = new FormData(event.currentTarget);
    const password = String(form.get("administrator_password") ?? "");
    const confirmation = String(form.get("confirm_password") ?? "");
    if (password !== confirmation) {
      setError("The passwords don’t match.");
      return;
    }

    setSubmitting(true);
    try {
      const result = await apiFetch<InitialSetupResponse>("auth/setup", {
        method: "POST",
        body: {
          company: {
            company_name: String(form.get("company_name") ?? "").trim(),
            legal_name: String(form.get("legal_name") ?? "").trim() || null,
            registration_number: String(form.get("registration_number") ?? "").trim() || null,
            tax_id: String(form.get("tax_id") ?? "").trim() || null,
            email: String(form.get("company_email") ?? "").trim() || null,
            phone: String(form.get("phone") ?? "").trim() || null,
            website: String(form.get("website") ?? "").trim() || null,
            business_address: String(form.get("business_address") ?? "").trim() || null,
          },
          administrator_email: String(form.get("administrator_email") ?? "").trim(),
          administrator_full_name: String(form.get("administrator_full_name") ?? "").trim() || null,
          administrator_password: password,
        },
      });
      await establishSession(result.access_token, result.expires_in);
      router.replace("/dashboard");
    } catch (cause) {
      if (cause instanceof ApiError && cause.status === 409) {
        setSetupRequired(false);
        setError("Company setup has already been completed. Sign in with your company account.");
      } else {
        setError(cause instanceof ApiError ? cause.message : "Company setup could not be completed. Try again.");
      }
    } finally {
      setSubmitting(false);
    }
  }

  if (setupRequired === null) {
    return (
      <div className="py-8 text-center" role={statusError ? "alert" : "status"}>
        <p className="text-sm text-muted-foreground">{statusError || "Checking company setup…"}</p>
        {statusError ? (
          <Button type="button" variant="outline" className="mt-4" onClick={() => {
            setStatusError("");
            setStatusAttempt((attempt) => attempt + 1);
          }}>
            Try again
          </Button>
        ) : null}
      </div>
    );
  }

  if (!setupRequired) {
    return (
      <div>
        <p className="text-xs font-semibold uppercase tracking-[0.14em] text-accent">Company setup</p>
        <h1 className="mt-2 text-title font-semibold tracking-tight">
          {companyConfigured ? "VENTRA is ready for sign in" : "Finish company setup"}
        </h1>
        <p className="mt-2 text-sm leading-6 text-muted-foreground">
          {companyConfigured
            ? "Initial company setup has already been completed. Ask your company administrator for an account."
            : "An administrator account already exists, so public registration is closed. Sign in with that administrator account, then create the company profile in Settings."}
        </p>
        <Button asChild className="mt-6 w-full"><Link href="/login">Go to sign in</Link></Button>
      </div>
    );
  }

  return (
    <div>
      <p className="text-xs font-semibold uppercase tracking-[0.14em] text-accent">First-time setup</p>
      <h1 className="mt-2 text-title font-semibold tracking-tight">Register your company</h1>
      <p className="mt-2 text-sm leading-6 text-muted-foreground">Create the company profile and its first administrator. Public setup closes after this step.</p>

      <form className="mt-6 space-y-7" onSubmit={submit}>
        <fieldset className="grid gap-4 sm:grid-cols-2">
          <legend className="mb-3 text-sm font-semibold">Company details</legend>
          <Field id="company_name" label="Company name" className="sm:col-span-2">
            <Input id="company_name" name="company_name" autoComplete="organization" maxLength={200} required className={inputClass} />
          </Field>
          <Field id="legal_name" label="Legal name">
            <Input id="legal_name" name="legal_name" autoComplete="organization" maxLength={250} className={inputClass} />
          </Field>
          <Field id="registration_number" label="Registration number">
            <Input id="registration_number" name="registration_number" maxLength={100} className={inputClass} />
          </Field>
          <Field id="tax_id" label="Tax ID">
            <Input id="tax_id" name="tax_id" maxLength={100} className={inputClass} />
          </Field>
          <Field id="company_email" label="Company email">
            <Input id="company_email" name="company_email" type="email" autoComplete="email" maxLength={320} className={inputClass} />
          </Field>
          <Field id="phone" label="Phone">
            <Input id="phone" name="phone" type="tel" autoComplete="tel" maxLength={50} className={inputClass} />
          </Field>
          <Field id="website" label="Website">
            <Input id="website" name="website" type="url" placeholder="https://example.com" maxLength={2048} className={inputClass} />
          </Field>
          <Field id="business_address" label="Business address" className="sm:col-span-2">
            <Textarea id="business_address" name="business_address" rows={2} maxLength={2000} className={inputClass} />
          </Field>
        </fieldset>

        <fieldset className="grid gap-4 border-t border-border pt-6 sm:grid-cols-2">
          <legend className="mb-3 text-sm font-semibold">First administrator</legend>
          <Field id="administrator_full_name" label="Your full name" className="sm:col-span-2">
            <Input id="administrator_full_name" name="administrator_full_name" autoComplete="name" maxLength={200} className={inputClass} />
          </Field>
          <Field id="administrator_email" label="Administrator work email" className="sm:col-span-2">
            <Input id="administrator_email" name="administrator_email" type="email" autoComplete="email" autoCapitalize="none" spellCheck={false} maxLength={320} required className={inputClass} />
          </Field>
          <Field id="administrator_password" label="Password">
            <Input id="administrator_password" name="administrator_password" type="password" autoComplete="new-password" minLength={12} maxLength={128} required className={inputClass} />
            <span className="mt-1 block text-xs text-muted-foreground">Use 12–128 characters.</span>
          </Field>
          <Field id="confirm_password" label="Confirm password">
            <Input id="confirm_password" name="confirm_password" type="password" autoComplete="new-password" minLength={12} maxLength={128} required className={inputClass} />
          </Field>
        </fieldset>

        {error ? <p role="alert" className="rounded-md border border-danger/30 bg-danger-soft px-3 py-2 text-sm text-danger">{error}</p> : null}
        <Button type="submit" className="w-full" loading={submitting}>Create company and administrator</Button>
        <p className="text-center text-xs leading-5 text-muted-foreground">Setup creates one company and the first administrator account. Employees and additional roles are managed inside VENTRA.</p>
      </form>
    </div>
  );
}
