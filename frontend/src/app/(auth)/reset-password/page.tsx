import type { Metadata } from "next";

import { AuthPlaceholder } from "@/components/shared/auth-placeholder";

export const metadata: Metadata = { title: "Reset password" };

export default function ResetPasswordPage() {
  return <AuthPlaceholder title="Reset password" description="Choose a new password for your account." />;
}
