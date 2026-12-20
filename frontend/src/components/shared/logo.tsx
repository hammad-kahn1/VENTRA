import { cn } from "@/lib/utils";

interface LogoProps {
  /** Hide the wordmark and show the mark only (collapsed sidebar). */
  compact?: boolean;
  /** Text colour scheme: "light" for dark backgrounds. */
  tone?: "light" | "dark";
  className?: string;
}

export function LogoMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" fill="none" aria-hidden className={cn("size-8 shrink-0", className)}>
      <rect width="32" height="32" rx="8" fill="#0E0E0E" />
      <path d="M8 9h4.2L16 19.4 19.8 9H24l-6.1 14h-3.8L8 9Z" fill="#C8843F" />
      <path d="M14.1 23h3.8l-1.9-4.3-1.9 4.3Z" fill="#F5F1C9" />
    </svg>
  );
}

export function Logo({ compact = false, tone = "light", className }: LogoProps) {
  return (
    <span className={cn("flex items-center gap-2.5", className)}>
      <LogoMark />
      {compact ? (
        <span className="sr-only">VENTRA</span>
      ) : (
        <span className="flex flex-col leading-none">
          <span
            className={cn(
              "text-[0.95rem] font-bold tracking-[0.18em]",
              tone === "light" ? "text-sidebar-foreground" : "text-foreground",
            )}
          >
            VENTRA
          </span>
          <span
            className={cn(
              "mt-1 text-[0.65rem] font-medium tracking-wide",
              tone === "light" ? "text-sidebar-muted" : "text-muted-foreground",
            )}
          >
            Enterprise, Simplified.
          </span>
        </span>
      )}
    </span>
  );
}
