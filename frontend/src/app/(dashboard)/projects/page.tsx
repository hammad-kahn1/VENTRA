import type { Metadata } from "next";
import { Suspense } from "react";

import { PageSkeleton } from "@/components/shared/skeletons";
import { ProjectsView } from "@/modules/projects/components/projects-view";

export const metadata: Metadata = { title: "Projects" };
// AuthGate intentionally withholds this protected page until the browser session is checked.
export const instant = false;

export default function ProjectsPage() {
  // The active tab comes from the URL, which is only known at request time.
  return (
    <Suspense fallback={<PageSkeleton />}>
      <ProjectsView />
    </Suspense>
  );
}
