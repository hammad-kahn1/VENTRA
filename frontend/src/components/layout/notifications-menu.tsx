"use client";

import { Bell, CheckCheck } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { useAuth } from "@/components/shared/auth-provider";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { cn, formatDateTime } from "@/lib/utils";
import {
  type AppNotification,
  useMarkAllRead,
  useMarkRead,
  useNotifications,
  useUnreadCount,
} from "@/modules/notifications/api";

export function NotificationsMenu() {
  const router = useRouter();
  const { user } = useAuth();
  const [open, setOpen] = useState(false);
  const unread = useUnreadCount(Boolean(user)).data?.unread ?? 0;
  const list = useNotifications(open);
  const markRead = useMarkRead();
  const markAll = useMarkAllRead();

  function openNotification(item: AppNotification) {
    if (!item.is_read) markRead.mutate(item.id);
    // Only in-app paths; the API enforces this too.
    if (item.link && item.link.startsWith("/") && !item.link.startsWith("//")) router.push(item.link);
  }

  const items = list.data ?? [];

  return (
    <DropdownMenu open={open} onOpenChange={setOpen}>
      <DropdownMenuTrigger asChild>
        <Button
          variant="ghost"
          size="icon"
          className="relative"
          aria-label={unread ? `Notifications, ${unread} unread` : "Notifications"}
        >
          <Bell aria-hidden />
          {unread ? (
            <span className="absolute right-1 top-1 flex min-w-4 items-center justify-center rounded-full bg-danger px-1 text-[10px] font-semibold leading-4 text-danger-foreground" aria-hidden>
              {unread > 99 ? "99+" : unread}
            </span>
          ) : null}
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-[min(24rem,calc(100vw-2rem))] p-0">
        <div className="flex items-center justify-between gap-3 px-4 py-3">
          <p className="text-sm font-semibold">Notifications</p>
          {unread ? (
            <Button
              variant="ghost"
              size="sm"
              loading={markAll.isPending}
              onClick={(event) => {
                event.preventDefault();
                markAll.mutate();
              }}
            >
              <CheckCheck aria-hidden /> Mark all read
            </Button>
          ) : null}
        </div>
        <DropdownMenuSeparator className="mx-0 my-0" />
        <div className="max-h-[min(26rem,60vh)] overflow-y-auto">
          {list.isPending ? (
            <p className="px-4 py-6 text-center text-sm text-muted-foreground" role="status">Loading notifications…</p>
          ) : list.error ? (
            <p className="px-4 py-6 text-center text-sm text-danger" role="alert">Notifications could not be loaded.</p>
          ) : items.length === 0 ? (
            <div className="px-5 py-7 text-center">
              <span className="mx-auto flex size-9 items-center justify-center rounded-lg bg-secondary text-primary">
                <Bell className="size-4" aria-hidden />
              </span>
              <p className="mt-3 text-sm font-medium">You’re all caught up</p>
              <p className="mt-1 text-xs leading-5 text-muted-foreground">
                Alerts about stock, approvals, payments, leave and tasks appear here.
              </p>
            </div>
          ) : (
            items.map((item) => (
              <DropdownMenuItem
                key={item.id}
                onSelect={() => openNotification(item)}
                className="flex items-start gap-3 rounded-none px-4 py-3"
              >
                <span
                  className={cn("mt-1.5 size-2 shrink-0 rounded-full", item.is_read ? "bg-transparent" : "bg-primary")}
                  aria-hidden
                />
                <span className="min-w-0 flex-1">
                  <span className={cn("block text-sm", item.is_read ? "text-muted-foreground" : "font-medium text-foreground")}>
                    {item.title}
                    {item.is_read ? null : <span className="sr-only"> (unread)</span>}
                  </span>
                  {item.body ? <span className="mt-0.5 block text-xs leading-5 text-muted-foreground">{item.body}</span> : null}
                  <span className="mt-1 block text-[11px] text-muted-foreground">{formatDateTime(item.created_at)}</span>
                </span>
              </DropdownMenuItem>
            ))
          )}
        </div>
        <DropdownMenuSeparator className="mx-0 my-0" />
        <DropdownMenuItem asChild className="rounded-none px-4 py-2.5">
          <Link href="/settings?tab=notifications">Notification preferences</Link>
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
