"use client";

import { ChevronDown, LifeBuoy, LogOut, Settings, UserRound } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";

import { Avatar } from "@/components/ui/avatar";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { toast } from "@/components/ui/sonner";
import { useAuth } from "@/components/shared/auth-provider";

export function ProfileMenu() {
  const router = useRouter();
  const { user, signOut } = useAuth();
  const email = user?.email ?? "";
  const displayName = email.split("@")[0] || "VENTRA user";

  return (
    <DropdownMenu>
      <DropdownMenuTrigger
        className="flex items-center gap-2 rounded-md p-1 transition-colors hover:bg-neutral-soft sm:pr-2"
        aria-label={`Account menu for ${displayName}`}
      >
        <Avatar name={displayName} />
        <span className="hidden text-left leading-tight md:block">
          <span className="block text-sm font-medium text-foreground">{displayName}</span>
          <span className="block text-xs text-muted-foreground">{email}</span>
        </span>
        <ChevronDown className="hidden size-4 text-muted-foreground md:block" aria-hidden />
      </DropdownMenuTrigger>
      <DropdownMenuContent className="w-60">
        <DropdownMenuLabel>
          <p className="font-medium">{displayName}</p>
          <p className="truncate text-xs font-normal text-muted-foreground">{email}</p>
        </DropdownMenuLabel>
        <DropdownMenuSeparator />
        <DropdownMenuItem asChild>
          <Link href="/settings?tab=profile">
            <UserRound aria-hidden /> My profile
          </Link>
        </DropdownMenuItem>
        <DropdownMenuItem asChild>
          <Link href="/settings">
            <Settings aria-hidden /> Settings
          </Link>
        </DropdownMenuItem>
        <DropdownMenuItem
          onSelect={() =>
            toast.info("Need help?", { description: "Contact your VENTRA administrator or support@ventra.app." })
          }
        >
          <LifeBuoy aria-hidden /> Help & support
        </DropdownMenuItem>
        <DropdownMenuSeparator />
        <DropdownMenuItem
          destructive
          onSelect={() => {
            void signOut().catch(() => undefined).finally(() => router.replace("/login"));
          }}
        >
          <LogOut aria-hidden /> Sign out
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
