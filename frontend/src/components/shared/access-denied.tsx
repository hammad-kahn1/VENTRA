import { ShieldAlert } from "lucide-react";

import { Card } from "@/components/ui/card";

import { EmptyState } from "./empty-state";

/** Shown in place of content the signed-in account is not permitted to see. */
export function AccessDenied({
  title = "You don’t have access to this area",
  description = "Ask your VENTRA administrator to grant your role the permission it needs.",
}: {
  title?: string;
  description?: string;
}) {
  return (
    <Card>
      <EmptyState icon={ShieldAlert} title={title} description={description} />
    </Card>
  );
}
