import type { Metadata } from "next";
import Link from "next/link";
import { ArrowRight, Boxes, ChartNoAxesCombined, ShieldCheck, Workflow } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Logo } from "@/components/shared/logo";

export const metadata: Metadata = {
  title: "VENTRA | Enterprise, Simplified",
  description: "One clear view of your company, people and operations with VENTRA.",
};

const features = [
  {
    icon: Workflow,
    title: "Order to cash, purchase to pay",
    description: "Quotations, sales orders, invoices and payments; purchase orders, goods receipts, supplier bills and payouts, all linked.",
  },
  {
    icon: ChartNoAxesCombined,
    title: "Stock and finance you can trust",
    description: "Live stock levels with reorder alerts, receivables and payables aging, and date-filtered reports you can export.",
  },
  {
    icon: ShieldCheck,
    title: "Access with purpose",
    description: "Standard roles for sales, accounting, inventory, purchasing and HR, enforced by the server and recorded in an audit log.",
  },
];

export default function HomePage() {
  return (
    <main className="min-h-dvh overflow-hidden bg-background">
      <header className="mx-auto flex w-full max-w-7xl items-center justify-between px-5 py-5 sm:px-8 lg:px-12">
        <Link href="/" aria-label="VENTRA home" className="rounded-md focus-visible:outline-offset-4">
          <Logo tone="dark" />
        </Link>
        <nav aria-label="Account" className="flex items-center gap-2 sm:gap-3">
          <Button asChild variant="ghost" size="sm">
            <Link href="/login">Sign in</Link>
          </Button>
          <Button asChild size="sm" className="hidden sm:inline-flex">
            <Link href="/register">Register your company</Link>
          </Button>
        </nav>
      </header>

      <section className="relative mx-auto grid w-full max-w-7xl gap-12 px-5 pb-16 pt-12 sm:px-8 sm:pb-24 sm:pt-20 lg:grid-cols-[1.05fr_0.95fr] lg:items-center lg:px-12 lg:pb-28 lg:pt-24">
        <div className="relative z-10 max-w-2xl">
          <p className="inline-flex items-center gap-2 rounded-full border border-border bg-card px-3 py-1.5 text-xs font-medium text-muted-foreground shadow-card">
            <span className="size-1.5 rounded-full bg-accent" aria-hidden />
            A clearer way to run your company
          </p>
          <h1 className="mt-6 max-w-xl text-4xl font-semibold leading-[1.08] tracking-tight text-foreground sm:text-5xl lg:text-6xl">
            Make room for
            <span className="block text-primary">better work.</span>
          </h1>
          <p className="mt-5 max-w-lg text-base leading-7 text-muted-foreground sm:text-lg">
            VENTRA brings your company’s people and operations together in one considered workspace.
            Less searching. More moving forward.
          </p>
          <div className="mt-8 flex flex-col gap-3 sm:flex-row">
            <Button asChild size="lg" className="h-11">
              <Link href="/register">
                Register your company
                <ArrowRight aria-hidden />
              </Link>
            </Button>
            <Button asChild variant="outline" size="lg" className="h-11">
              <Link href="/login">Sign in to VENTRA</Link>
            </Button>
          </div>
          <p className="mt-4 text-xs text-muted-foreground">
            Built for one company, with the right access for every employee.
          </p>
        </div>

        <div className="relative mx-auto w-full max-w-lg lg:max-w-none" aria-hidden>
          <div className="absolute -inset-6 rounded-[2rem] bg-secondary/70 blur-2xl" />
          <div className="relative overflow-hidden rounded-2xl border border-border bg-card p-5 shadow-overlay sm:p-7">
            <div className="flex items-start justify-between gap-4 border-b border-border pb-5">
              <div>
                <p className="text-xs font-medium uppercase tracking-[0.14em] text-muted-foreground">Your company, in view</p>
                <p className="mt-2 text-lg font-semibold tracking-tight">One workspace. Clear direction.</p>
              </div>
              <span className="flex size-10 shrink-0 items-center justify-center rounded-lg bg-secondary text-primary">
                <Boxes className="size-5" />
              </span>
            </div>
            <div className="mt-5 grid gap-3 sm:grid-cols-2">
              {[
                ["Sales & CRM", "Customers, quotes, orders, invoices"],
                ["Supply", "Purchasing, receiving and stock"],
                ["Finance", "Payments, aging and reports"],
                ["People", "HR, leave and project tasks"],
              ].map(([title, description], index) => (
                <div key={title} className="rounded-xl border border-border bg-background p-4">
                  <span className={`mb-4 block h-1 w-10 rounded-full ${index % 2 ? "bg-accent" : "bg-primary"}`} />
                  <p className="text-sm font-semibold">{title}</p>
                  <p className="mt-1 text-xs leading-5 text-muted-foreground">{description}</p>
                </div>
              ))}
            </div>
            <div className="mt-4 flex items-center gap-3 rounded-xl bg-sidebar px-4 py-3 text-sidebar-foreground">
              <span className="flex size-8 items-center justify-center rounded-md bg-accent text-foreground">
                <ShieldCheck className="size-4" />
              </span>
              <div>
                <p className="text-xs font-medium">Designed for confident access</p>
                <p className="mt-0.5 text-[0.68rem] text-sidebar-muted">Your administrator controls employee roles.</p>
              </div>
            </div>
          </div>
        </div>
      </section>

      <section className="border-y border-border bg-card/70">
        <div className="mx-auto grid w-full max-w-7xl gap-8 px-5 py-12 sm:px-8 sm:py-16 md:grid-cols-3 lg:px-12">
          {features.map(({ icon: Icon, title, description }) => (
            <article key={title} className="flex gap-4">
              <span className="flex size-10 shrink-0 items-center justify-center rounded-lg bg-secondary text-primary">
                <Icon className="size-5" aria-hidden />
              </span>
              <div>
                <h2 className="text-sm font-semibold">{title}</h2>
                <p className="mt-1.5 max-w-sm text-sm leading-6 text-muted-foreground">{description}</p>
              </div>
            </article>
          ))}
        </div>
      </section>

      <footer className="mx-auto flex w-full max-w-7xl flex-col gap-3 px-5 py-6 text-xs text-muted-foreground sm:flex-row sm:items-center sm:justify-between sm:px-8 lg:px-12">
        <p>© VENTRA. Enterprise, Simplified.</p>
        <Link href="/login" className="w-fit rounded-sm text-primary hover:underline">Sign in to your company</Link>
      </footer>
    </main>
  );
}
