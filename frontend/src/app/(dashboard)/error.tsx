"use client";

import { ErrorState } from "@/components/shared/error-state";
import { Card } from "@/components/ui/card";

export default function DashboardError({ error, retry }: { error: Error & { digest?: string }; retry: () => void }) {
  return (
    <Card>
      <ErrorState
        title="This page couldn't be displayed"
        description="An unexpected error occurred. Try again, and contact your administrator if it keeps happening."
        error={error}
        onRetry={retry}
      />
    </Card>
  );
}
