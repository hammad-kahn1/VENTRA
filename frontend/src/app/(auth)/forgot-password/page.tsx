import type { Metadata } from "next";

import { AuthPlaceholder } from "@/components/shared/auth-placeholder";

export const metadata: Metadata = { title: "Forgot password" };

export default function ForgotPasswordPage() {
  return <AuthPlaceholder title="Forgot password" description="We'll email you a link to reset your password." />;
}
