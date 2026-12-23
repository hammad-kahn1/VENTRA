# VENTRA Frontend

Web client for **VENTRA — Enterprise, Simplified.** It is built with Next.js
(App Router) and TypeScript and talks to the FastAPI backend in `../backend`.

VENTRA includes a public homepage, one-time company setup, API-backed sign-in,
and a protected dashboard. The initial setup creates one company profile and
the first administrator. Company administrators can create employee accounts
and assign existing backend roles from Settings. ERP business modules remain
separate work and must be connected to their APIs before operational use.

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
cp .env.example .env.local
npm install
npm run dev                  # http://localhost:3000
```

The backend must be running with its database migrations applied. Configure
`NEXT_PUBLIC_API_BASE_URL` to the API origin, and configure the matching browser
origin in the backend's `CORS_ALLOWED_ORIGINS`.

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
When you point the app at a real backend, add its origin to the backend's
`CORS_ALLOWED_ORIGINS`.

### Authentication and setup

- `/` is the public VENTRA homepage.
- `/register` is available only while the backend reports that no company and
  no user account have been created. The backend enforces this on submission,
  so hiding or changing the form cannot reopen setup.
- `/login` authenticates against the backend and stores its short-lived bearer
  token for the current browser tab. Signing out revokes the token server-side.
- Dashboard routes validate the token against `/auth/me` before rendering.
- Settings > Users & roles uses the existing user and RBAC APIs.
- Settings > Notifications saves per-account email and in-app preferences.
  Alert delivery remains unconfigured until a notification service is connected.

## Project structure

```
frontend/
  public/{images,logos,icons}
  src/
    app/
      (auth)/          login, register, forgot-password, reset-password
      (dashboard)/     layout.tsx (AppShell) + one folder per module
    components/        shared across modules
      ui/              primitives: button, input, select, dialog, sheet, menu, tabs, table…
      layout/          AppShell, Sidebar, Topbar, PageHeader, Breadcrumbs, search, menus
      navigation/      NavItem, NavGroup, Tabs, Pagination
      tables/          DataTable and its TanStack Table feature set
      forms/           FormField, TextInput, SelectField, DatePicker, TextareaField, FormActions
      charts/          ChartCard, AreaTrendChart, BarComparisonChart, legend/tooltip/table view
      shared/          StatCard, StatusBadge, EmptyState, ErrorState, DetailPanel,
                       ConfirmDialog, FormDialog, Field, DocumentLines, DateRangeFilter,
                       RequirePermission, AccessDenied, auth provider, skeletons, logo
    modules/<module>/  feature views and dialogs for each ERP area
    hooks/             generic React hooks
    lib/api/           fetch client (ApiError, idempotency keys), shared types, query keys
                       and permission-aware list hooks (resources.ts), paged fetchAll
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
2. Read records with the shared hooks in `@/lib/api/resources` (they are
   disabled when the account lacks the read permission). After a mutation,
   call `useInvalidate()` with the affected `keys`. Gate actions with
   `useAuth().can(...)`; the API enforces the same permissions.
3. Export `const instant = false` from protected pages, and wrap views that
   read `useSearchParams` in `<Suspense>`.
4. Render loading, empty and error states. `DataTable`, the chart wrappers,
   `EmptyState` and `ErrorState` handle them for you.
5. Put create/edit forms in a `FormDialog` with `Field` controls, validate before
   submitting, show the API's message on failure, and confirm destructive or
   irreversible actions with `ConfirmDialog`. Use `useAction()` for one-click
   mutations; it handles busy state and toasts.

## Module status

All dashboard routes are connected to the backend API; none use mock data.
Password recovery uses administrator-issued reset links
(`/reset-password#token=…`); the token is read from the URL fragment and removed
from the address bar. Email delivery is not connected.
