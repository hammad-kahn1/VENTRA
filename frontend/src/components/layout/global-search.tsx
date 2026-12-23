"use client";

import { CornerDownLeft, Search } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useId, useMemo, useState } from "react";

import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { useAuth } from "@/components/shared/auth-provider";
import { visibleNavSections } from "@/config/navigation";
import { cn } from "@/lib/utils";

interface SearchEntry {
  title: string;
  href: string;
  group: string;
  description?: string;
}


/**
 * Global search. Until record search is available from the API it jumps
 * between modules. Opens with Ctrl/⌘ + K or "/".
 */
export function GlobalSearch() {
  const router = useRouter();
  const listId = useId();
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [activeIndex, setActiveIndex] = useState(0);
  const { can } = useAuth();
  const entries: SearchEntry[] = useMemo(
    () =>
      visibleNavSections(can).flatMap((section) =>
        section.items.map((item) => ({
          title: item.title,
          href: item.href,
          group: section.title,
          description: item.description,
        })),
      ),
    [can],
  );

  const results = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return entries;
    return entries.filter((entry) =>
      [entry.title, entry.group, entry.description ?? ""].some((text) =>
        text.toLowerCase().includes(q),
      ),
    );
  }, [entries, query]);

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      const target = event.target as HTMLElement | null;
      const typing =
        target?.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(target?.tagName ?? "");
      if ((event.key === "k" && (event.metaKey || event.ctrlKey)) || (event.key === "/" && !typing)) {
        event.preventDefault();
        setOpen(true);
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  function changeOpen(next: boolean) {
    setOpen(next);
    if (!next) {
      setQuery("");
      setActiveIndex(0);
    }
  }

  function go(entry: SearchEntry | undefined) {
    if (!entry) return;
    changeOpen(false);
    router.push(entry.href);
  }

  function onInputKeyDown(event: React.KeyboardEvent<HTMLInputElement>) {
    if (event.key === "ArrowDown") {
      event.preventDefault();
      setActiveIndex((index) => Math.min(index + 1, results.length - 1));
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setActiveIndex((index) => Math.max(index - 1, 0));
    } else if (event.key === "Enter") {
      event.preventDefault();
      go(results[activeIndex]);
    }
  }

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="flex h-9 w-full max-w-md items-center gap-2 rounded-md border border-border bg-muted px-3 text-sm text-muted-foreground transition-colors hover:border-subtle"
        aria-label="Search VENTRA"
        aria-keyshortcuts="Control+K Meta+K /"
      >
        <Search className="size-4 shrink-0" aria-hidden />
        <span className="flex-1 truncate text-left">Search modules, records…</span>
        <kbd className="hidden rounded border border-border bg-card px-1.5 py-0.5 font-sans text-[0.7rem] font-medium sm:inline">
          Ctrl K
        </kbd>
      </button>

      <Dialog open={open} onOpenChange={changeOpen}>
        <DialogContent showClose={false} className="top-[15%] max-w-xl translate-y-0 gap-0 p-0">
          <DialogTitle className="sr-only">Search</DialogTitle>
          <DialogDescription className="sr-only">
            Type to filter modules, use the arrow keys to choose and Enter to open.
          </DialogDescription>
          <div className="flex items-center gap-3 border-b border-border px-4">
            <Search className="size-4 shrink-0 text-muted-foreground" aria-hidden />
            <input
              autoFocus
              value={query}
              onChange={(event) => {
                setQuery(event.target.value);
                setActiveIndex(0);
              }}
              onKeyDown={onInputKeyDown}
              placeholder="Search modules…"
              role="combobox"
              aria-expanded
              aria-controls={listId}
              aria-activedescendant={results[activeIndex] ? `${listId}-${activeIndex}` : undefined}
              aria-label="Search"
              className="h-12 flex-1 bg-transparent text-sm outline-none placeholder:text-muted-foreground focus-visible:outline-none"
            />
          </div>
          <ul id={listId} role="listbox" aria-label="Results" className="max-h-80 overflow-y-auto p-2">
            {results.length === 0 ? (
              <li className="px-3 py-8 text-center text-sm text-muted-foreground">
                No results for “{query}”.
              </li>
            ) : (
              results.map((entry, index) => (
                <li
                  key={entry.href}
                  id={`${listId}-${index}`}
                  role="option"
                  aria-selected={index === activeIndex}
                  onMouseMove={() => setActiveIndex(index)}
                  onClick={() => go(entry)}
                  className={cn(
                    "flex cursor-pointer items-center gap-3 rounded-md px-3 py-2.5",
                    index === activeIndex && "bg-highlight/70",
                  )}
                >
                  <div className="min-w-0 flex-1">
                    <p className="text-sm font-medium text-foreground">{entry.title}</p>
                    {entry.description ? (
                      <p className="truncate text-xs text-muted-foreground">{entry.description}</p>
                    ) : null}
                  </div>
                  {index === activeIndex ? (
                    <CornerDownLeft className="size-4 text-muted-foreground" aria-hidden />
                  ) : null}
                </li>
              ))
            )}
          </ul>
        </DialogContent>
      </Dialog>
    </>
  );
}
