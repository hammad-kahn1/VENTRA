import type { Metadata } from "next";

import { ModulePlaceholder } from "@/components/shared/module-placeholder";
import { projectsModule } from "@/modules/projects";

export const metadata: Metadata = { title: "Projects" };

export default function ProjectsPage() {
  return <ModulePlaceholder info={projectsModule} />;
}
