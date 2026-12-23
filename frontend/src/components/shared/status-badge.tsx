import { CheckCircle2, Circle, CircleDashed, Clock, XCircle, type LucideIcon } from "lucide-react";

import { Badge } from "@/components/ui/badge";

export type StatusTone = "success" | "warning" | "danger" | "info" | "neutral";

/** Maps common ERP document statuses to a tone. Unknown statuses render as neutral. */
const statusTones: Record<string, StatusTone> = {
  active: "success",
  paid: "success",
  completed: "success",
  fulfilled: "success",
  received: "success",
  approved: "success",
  accepted: "success",
  done: "success",
  submitted: "info",
  issued: "info",
  planned: "info",
  "on leave": "info",
  todo: "neutral",
  "on hold": "warning",
  terminated: "danger",
  high: "danger",
  medium: "warning",
  low: "neutral",
  unpaid: "info",
  confirmed: "info",
  sent: "info",
  open: "info",
  "in progress": "info",
  draft: "neutral",
  inactive: "neutral",
  archived: "neutral",
  pending: "warning",
  "partially paid": "warning",
  "partly paid": "warning",
  expired: "neutral",
  "partially received": "warning",
  "low stock": "warning",
  overdue: "danger",
  cancelled: "danger",
  rejected: "danger",
  "out of stock": "danger",
};

const toneIcons: Record<StatusTone, LucideIcon> = {
  success: CheckCircle2,
  warning: Clock,
  danger: XCircle,
  info: Circle,
  neutral: CircleDashed,
};

interface StatusBadgeProps {
  status: string;
  /** Override the tone inferred from the status text. */
  tone?: StatusTone;
  className?: string;
}

/** Status pill. Pairs colour with an icon and text so state is never conveyed by colour alone. */
export function StatusBadge({ status, tone, className }: StatusBadgeProps) {
  const resolved = tone ?? statusTones[status.toLowerCase()] ?? "neutral";
  const Icon = toneIcons[resolved];
  return (
    <Badge tone={resolved} className={className}>
      <Icon aria-hidden />
      <span>{status}</span>
    </Badge>
  );
}
