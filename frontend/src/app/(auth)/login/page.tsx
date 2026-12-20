import type { Metadata } from "next";

import { AuthPlaceholder } from "@/components/shared/auth-placeholder";

export const metadata: Metadata = { title: "Sign in" };

export default function LoginPage() {
  return <AuthPlaceholder title="Sign in" description="Sign in to your VENTRA workspace." />;
}
