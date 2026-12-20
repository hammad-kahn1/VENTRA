import type { Metadata } from "next";

import { CompanyRegistrationForm } from "@/components/shared/company-registration-form";

export const metadata: Metadata = { title: "Register your company" };

export default function RegisterPage() {
  return <CompanyRegistrationForm />;
}
