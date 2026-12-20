"use client";

import { useEffect, useState } from "react";
import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { FormActions, TextareaField, TextInput } from "@/components/forms";
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import { ApiError, apiFetch } from "@/lib/api/client";
import { toast } from "@/components/ui/sonner";

const companyFormSchema = z.object({
  companyName: z.string().trim().min(1, "Company name is required.").max(200),
  legalName: z.string().max(250),
  registrationNumber: z.string().max(100),
  taxId: z.string().max(100),
  email: z.union([z.email("Enter a valid email."), z.literal("")]),
  phone: z.string().max(50),
  website: z.union([z.url("Enter a valid URL, including https://."), z.literal("")]),
  businessAddress: z.string().max(2000),
});

type CompanyFormValues = z.infer<typeof companyFormSchema>;
interface CompanyProfile {
  id: number;
  company_name: string;
  legal_name: string | null;
  registration_number: string | null;
  tax_id: string | null;
  email: string | null;
  phone: string | null;
  website: string | null;
  business_address: string | null;
  created_at: string;
  updated_at: string;
}

const emptyValues: CompanyFormValues = {
  companyName: "",
  legalName: "",
  registrationNumber: "",
  taxId: "",
  email: "",
  phone: "",
  website: "",
  businessAddress: "",
};

function toFormValues(profile: CompanyProfile): CompanyFormValues {
  return {
    companyName: profile.company_name,
    legalName: profile.legal_name ?? "",
    registrationNumber: profile.registration_number ?? "",
    taxId: profile.tax_id ?? "",
    email: profile.email ?? "",
    phone: profile.phone ?? "",
    website: profile.website ?? "",
    businessAddress: profile.business_address ?? "",
  };
}

export function CompanyProfileForm() {
  const [loading, setLoading] = useState(true);
  const [profileExists, setProfileExists] = useState(false);
  const [loadError, setLoadError] = useState("");
  const { control, handleSubmit, reset, formState } = useForm<CompanyFormValues>({
    resolver: zodResolver(companyFormSchema),
    defaultValues: emptyValues,
  });

  useEffect(() => {
    let active = true;
    void apiFetch<CompanyProfile>("company-profile", { cache: "no-store" })
      .then((profile) => {
        if (active) {
          reset(toFormValues(profile));
          setProfileExists(true);
        }
      })
      .catch((error: unknown) => {
        if (!active) return;
        if (error instanceof ApiError && error.status === 404) {
          reset(emptyValues);
          setProfileExists(false);
        } else {
          setLoadError(error instanceof ApiError ? error.message : "Company details could not be loaded.");
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [reset]);

  async function onSubmit(values: CompanyFormValues) {
    const payload = {
      company_name: values.companyName,
      legal_name: values.legalName || null,
      registration_number: values.registrationNumber || null,
      tax_id: values.taxId || null,
      email: values.email || null,
      phone: values.phone || null,
      website: values.website || null,
      business_address: values.businessAddress || null,
    };
    try {
      const saved = await apiFetch<CompanyProfile>("company-profile", {
        method: profileExists ? "PUT" : "POST",
        body: payload,
      });
      reset(toFormValues(saved));
      setProfileExists(true);
      toast.success("Company profile saved");
    } catch (error) {
      toast.error(error instanceof ApiError ? error.message : "Company profile could not be saved.");
    }
  }

  return (
    <Card>
      <form onSubmit={handleSubmit(onSubmit)} noValidate>
        <CardHeader>
          <div>
            <CardTitle>Company profile</CardTitle>
            <CardDescription>
              {profileExists
                ? "Details for the single VENTRA company installation."
                : "Complete the company profile for this VENTRA installation."}
            </CardDescription>
          </div>
        </CardHeader>
        <CardContent className="grid gap-5 md:grid-cols-2">
          {loading ? <p className="text-sm text-muted-foreground md:col-span-2">Loading company details…</p> : null}
          {!loading && loadError ? <p role="alert" className="text-sm text-danger md:col-span-2">{loadError}</p> : null}
          <TextInput control={control} name="companyName" label="Company name" required autoComplete="organization" disabled={loading || !!loadError} />
          <TextInput control={control} name="legalName" label="Legal name" disabled={loading || !!loadError} />
          <TextInput control={control} name="registrationNumber" label="Registration number" disabled={loading || !!loadError} />
          <TextInput control={control} name="taxId" label="Tax ID" disabled={loading || !!loadError} />
          <TextInput control={control} name="email" label="Company email" type="email" autoComplete="email" disabled={loading || !!loadError} />
          <TextInput control={control} name="phone" label="Phone" type="tel" autoComplete="tel" disabled={loading || !!loadError} />
          <TextInput control={control} name="website" label="Website" type="url" disabled={loading || !!loadError} />
          <TextareaField control={control} name="businessAddress" label="Business address" rows={3} className="md:col-span-2" disabled={loading || !!loadError} />
        </CardContent>
        <CardFooter className="justify-end">
          <FormActions
            submitLabel={profileExists ? "Save company details" : "Create company profile"}
            isSubmitting={formState.isSubmitting}
            submitDisabled={loading || !!loadError || !formState.isDirty}
          />
        </CardFooter>
      </form>
    </Card>
  );
}
