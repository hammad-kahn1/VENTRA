import * as React from "react";

import { cn, initials } from "@/lib/utils";

export function Avatar({
  name,
  className,
  ...props
}: React.ComponentProps<"span"> & { name: string }) {
  return (
    <span
      aria-hidden
      className={cn(
        "inline-flex size-8 shrink-0 items-center justify-center rounded-full bg-accent text-xs font-semibold text-accent-foreground",
        className,
      )}
      {...props}
    >
      {initials(name)}
    </span>
  );
}
