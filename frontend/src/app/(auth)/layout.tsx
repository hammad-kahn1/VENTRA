import { Logo } from "@/components/shared/logo";

export default function AuthLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="grid min-h-dvh lg:grid-cols-2">
      <aside className="hidden flex-col justify-between bg-sidebar p-10 text-sidebar-foreground lg:flex">
        <Logo />
        <div className="max-w-md">
          <p className="text-display font-semibold tracking-tight">Run sales, stock and finance from one place.</p>
          <p className="mt-3 text-sm text-sidebar-muted">
            VENTRA brings customers, orders, inventory and accounting together so your team works from the same numbers.
          </p>
        </div>
        <p className="text-xs text-sidebar-muted">Enterprise, Simplified.</p>
      </aside>
      <main className="flex items-center justify-center p-6 sm:p-10">
        <div className="w-full max-w-sm">
          <div className="mb-8 lg:hidden">
            <Logo tone="dark" />
          </div>
          {children}
        </div>
      </main>
    </div>
  );
}
