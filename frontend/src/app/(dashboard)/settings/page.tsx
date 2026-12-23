import type { Metadata } from "next";
import { Suspense } from "react";

import { PageSkeleton } from "@/components/shared/skeletons";
import { SettingsView } from "@/modules/settings/components/settings-view";

export const metadata: Metadata = { title: "Settings" };
// AuthGate intentionally withholds this protected page until the browser session is checked.
export const instant = false;

export default function SettingsPage() {
  // The active tab comes from the URL, which is only known at request time.
  return (
    <Suspense fallback={<PageSkeleton />}>
      <SettingsView />
    </Suspense>
  );
}
