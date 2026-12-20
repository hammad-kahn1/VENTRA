# VENTRA Frontend

Web client for **VENTRA — Enterprise, Simplified.** It is built with Next.js
(App Router) and TypeScript and talks to the FastAPI backend in `../backend`.

Milestone 1 (Foundation) is complete: the design system, the app shell, and the
shared components every module builds on. Dashboard, CRM and Settings run on
demo data. The other modules show what they will do and arrive in later
milestones.

## Stack

| Concern | Library |
| --- | --- |
| Framework | Next.js 16 (App Router, Cache Components), React 19, TypeScript |
| Styling | Tailwind CSS v4 with semantic CSS-variable tokens |
| UI primitives | shadcn/ui-style components on Radix (`radix-ui`) |
| Icons | Lucide React (the only icon set) |
| Server state | TanStack Query |
| Tables | TanStack Table v9 |
| Client state | Zustand |
| Forms | React Hook Form + Zod |
| Charts | Recharts |
| Toasts | Sonner |

## Getting started

Requires Node.js 20.9 or later.

```bash
cd frontend
cp .env.example .env.local   # optional; demo data works without a backend
npm install
npm run dev                  # http://localhost:3000
```

| Script | Purpose |
| --- | --- |
| `npm run dev` | Development server |
| `npm run build` | Production build (also type-checks) |
| `npm start` | Serve the production build |
| `npm run lint` | ESLint |
| `npx tsc --noEmit` | Type-check only |

### Environment

| Variable | Default | Meaning |
| --- | --- | --- |
| `NEXT_PUBLIC_API_BASE_URL` | `http://localhost:8000/api/v1` | API base URL, including the version prefix |
| `NEXT_PUBLIC_USE_MOCK_API` | `true` | Use bundled demo data instead of the API |

When you point the app at a real backend, add its origin to the backend's
`CORS_ALLOWED_ORIGINS`.

### Previewing states

Every data screen handles loading, empty and error states. Add a query
parameter to any demo page to see them:

- `?demo=empty`: every list and chart returns no data.
- `?demo=error`: every request fails, and you can retry.

## Project structure

```
frontend/
  public/{images,logos,icons}
  src/
    app/
      (auth)/          login, forgot-password, reset-password (Milestone 2)
      (dashboard)/     layout.tsx (AppShell) + one folder per module
    components/        shared across modules
      ui/              primitives: button, input, select, dialog, sheet, menu, tabs, table…
      layout/          AppShell, Sidebar, Topbar, PageHeader, Breadcrumbs, search, menus
      navigation/      NavItem, NavGroup, Tabs, Pagination
      tables/          DataTable and its TanStack Table feature set
      forms/           FormField, TextInput, SelectField, DatePicker, TextareaField, FormActions
      charts/          ChartCard, AreaTrendChart, BarComparisonChart, legend/tooltip/table view
      shared/          StatCard, StatusBadge, EmptyState, ErrorState, DetailPanel,
                       ConfirmDialog, skeletons, providers, logo
    modules/<module>/  feature code: components, api hooks, schemas, types, demo data
    hooks/             generic React hooks
    lib/api/           fetch client (ApiError), QueryClient, demo-data helpers
    lib/utils/         cn(), formatting
    lib/validations/   shared Zod building blocks
    stores/            Zustand stores (sidebar, navigation groups)
    types/             shared types
    config/            site config and the navigation map
```

**Rule:** a component used by more than one module goes in `components/`, and
feature-specific code goes in `modules/<module>/`. A module page in `app/`
stays thin: it imports a view from its module.

## Design system

All colours are semantic tokens declared in `src/app/globals.css`. Components
use names such as `bg-primary` or `text-muted-foreground`, never raw hex values,
so a dark theme only needs a second set of variables under `.dark`.

| Token | Value | Use |
| --- | --- | --- |
| `background` | `#F7F3EA` linen | Page background |
| `card` / `popover` | `#FFFFFF` | Surfaces |
| `foreground` | `#0E0E0E` ink | Body text |
| `primary` | `#5A3E2B` brown | Primary buttons, links, focus ring |
| `accent` | `#C8843F` copper | Active navigation, highlights, chart series 1 |
| `secondary` / `highlight` | `#F3EDC8` / `#F5F1C9` cream | Icon tiles, hovers, selection |
| `sidebar` | `#2A2522` charcoal | Sidebar and auth panel |
| `subtle` / `input` | `#9A948C` stone | Input borders, sidebar labels |
| `muted-foreground` | `#686259` | Secondary text (charcoal × stone, at least 5.4:1 contrast) |
| `success` `warning` `danger` `info` | muted greens, browns, reds, blues | Status only, always with an icon and a label |

- **Type:** Inter. Titles use `text-title` (24px) or `text-display` (30px),
  card titles 16px semibold, and body text 14px.
- **Radius:** 8px (`rounded-sm`) on small controls, 10px (`rounded-md`) on
  inputs and buttons, 12px (`rounded-lg`) on cards.
- **Spacing:** the Tailwind 4px scale. Cards use 20px padding, sections are
  24px apart, and pages use 16/24/32px gutters from mobile to desktop.
- **Charts:** series colours are assigned in a fixed order: copper, blue, aqua,
  violet. That order was checked for colour-blind separation. Every chart has a
  legend (when it has two or more series), a tooltip, an empty state, an error
  state with retry, and a **View as table** toggle.

## Accessibility

- A **Skip to content** link, landmarks, and `aria-current` on the active
  navigation item.
- Every control can be reached with the keyboard and has a visible focus ring.
  Table rows that open a record respond to Enter and Space, and sortable headers
  expose `aria-sort`.
- Form fields are linked to their label, hint and inline error. A submit
  button is disabled while it is busy, so a form can't be submitted twice.
- Status is never shown by colour alone: badges add an icon and text, and stat
  trends add an arrow and screen-reader text.
- Motion is reduced when `prefers-reduced-motion` is set.

## Conventions for new screens

1. Add the route under `src/app/(dashboard)/<module>/page.tsx` and render a view
   from `src/modules/<module>/components`.
2. Fetch data with a TanStack Query hook in `modules/<module>/api.ts`, using
   `apiFetch` from `@/lib/api`.
3. Render loading, empty and error states. `DataTable`, the chart wrappers,
   `EmptyState` and `ErrorState` handle them for you.
4. Build forms with React Hook Form, a Zod schema in the module, and the
   components from `@/components/forms`.

## Roadmap

- **Milestone 2:** sign in, forgot password and reset password screens,
  connected to `/api/v1/auth`, with session handling and protected routes.
- Later milestones connect each module to the API: Inventory, Sales and
  Purchasing, Accounting and Finance, Reports, HR and Projects.
