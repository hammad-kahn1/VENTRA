import { AuthGate } from "@/components/shared/auth-gate";

/** Print views: signed in, but without the app shell, so only the document prints. */
export default function PrintLayout({ children }: { children: React.ReactNode }) {
  return (
    <AuthGate>
      <div className="min-h-dvh bg-white print:bg-white">{children}</div>
    </AuthGate>
  );
}
