"use client";

import { Bell } from "lucide-react";
import Link from "next/link";

import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";

export function NotificationsMenu() {
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" size="icon" aria-label="Notifications">
          <Bell aria-hidden />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-[min(22rem,calc(100vw-2rem))] p-0">
        <div className="px-4 py-3">
          <p className="text-sm font-semibold">Notifications</p>
        </div>
        <DropdownMenuSeparator className="mx-0 my-0" />
        <div className="px-5 py-7 text-center">
          <span className="mx-auto flex size-9 items-center justify-center rounded-lg bg-secondary text-primary">
            <Bell className="size-4" aria-hidden />
          </span>
          <p className="mt-3 text-sm font-medium">No notifications yet</p>
          <p className="mt-1 text-xs leading-5 text-muted-foreground">Alerts will appear here when notification delivery is enabled.</p>
        </div>
        <DropdownMenuSeparator className="mx-0 my-0" />
        <DropdownMenuItem asChild>
          <Link href="/settings?tab=notifications">Notification preferences</Link>
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
