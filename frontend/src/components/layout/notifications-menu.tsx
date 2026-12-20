"use client";

import { Bell, CheckCheck, FileText, PackageX, Wallet } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { cn } from "@/lib/utils";

interface Notification {
  id: string;
  title: string;
  body: string;
  time: string;
  href: string;
  icon: typeof Bell;
  read: boolean;
}

const initialNotifications: Notification[] = [
  {
    id: "n1",
    title: "Low stock",
    body: "Steel bracket M8 is below its reorder point.",
    time: "12 min ago",
    href: "/inventory",
    icon: PackageX,
    read: false,
  },
  {
    id: "n2",
    title: "Invoice overdue",
    body: "INV-1042 for Northwind Traders is 5 days overdue.",
    time: "1 h ago",
    href: "/accounting",
    icon: FileText,
    read: false,
  },
  {
    id: "n3",
    title: "Payment received",
    body: "$12,400.00 from Contoso Ltd was recorded.",
    time: "Yesterday",
    href: "/finance",
    icon: Wallet,
    read: true,
  },
];

export function NotificationsMenu() {
  const [items, setItems] = useState(initialNotifications);
  const unread = items.filter((item) => !item.read).length;

  function markRead(id: string) {
    setItems((current) => current.map((item) => (item.id === id ? { ...item, read: true } : item)));
  }

  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button
          variant="ghost"
          size="icon"
          className="relative"
          aria-label={unread ? `Notifications, ${unread} unread` : "Notifications"}
        >
          <Bell aria-hidden />
          {unread ? (
            <span className="absolute right-1.5 top-1.5 size-2 rounded-full bg-accent ring-2 ring-card" />
          ) : null}
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent className="w-[min(22rem,calc(100vw-2rem))] p-0">
        <div className="flex items-center justify-between px-4 py-3">
          <p className="text-sm font-semibold">Notifications</p>
          <Button
            variant="link"
            size="sm"
            disabled={!unread}
            onClick={() => setItems((current) => current.map((item) => ({ ...item, read: true })))}
            className="text-xs"
          >
            <CheckCheck aria-hidden />
            Mark all as read
          </Button>
        </div>
        <DropdownMenuSeparator className="mx-0 my-0" />
        <div className="max-h-80 overflow-y-auto p-1">
          {items.map((item) => (
            <DropdownMenuItem key={item.id} asChild className="items-start gap-3 py-2.5">
              <Link href={item.href} onClick={() => markRead(item.id)}>
                <span
                  className={cn(
                    "mt-0.5 flex size-8 shrink-0 items-center justify-center rounded-md",
                    item.read ? "bg-neutral-soft" : "bg-secondary",
                  )}
                >
                  <item.icon aria-hidden className={item.read ? "" : "!text-primary"} />
                </span>
                <span className="min-w-0 flex-1">
                  <span className="flex items-center gap-2">
                    <span className={cn("text-sm", item.read ? "font-medium" : "font-semibold")}>
                      {item.title}
                    </span>
                    {item.read ? null : <span className="sr-only">(unread)</span>}
                  </span>
                  <span className="mt-0.5 block text-xs text-muted-foreground">{item.body}</span>
                  <span className="mt-1 block text-[0.7rem] text-muted-foreground">{item.time}</span>
                </span>
                {item.read ? null : (
                  <span aria-hidden className="mt-2 size-2 shrink-0 rounded-full bg-accent" />
                )}
              </Link>
            </DropdownMenuItem>
          ))}
        </div>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
