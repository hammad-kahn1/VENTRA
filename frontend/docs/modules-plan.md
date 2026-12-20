# VENTRA modules plan

How each placeholder module becomes a working screen, which backend endpoints it uses, and what the backend does not offer yet.

Everything below was read from `backend/app/api/v1/*` and `backend/app/schemas/*`. All URLs are relative to `NEXT_PUBLIC_API_BASE_URL` (default `http://localhost:8000/api/v1`).

## Rules the whole API shares

| Topic | How the backend behaves | What the frontend does |
|---|---|---|
| Auth | `Authorization: Bearer <token>` from `POST /auth/login`; `GET /auth/me` returns `{id, email, is_active, created_at}` | Already handled by `apiFetch` and `AuthProvider` |
| Permissions | Each write needs a permission code, e.g. `quotations:create`. A missing permission returns **403** | `/auth/me` returns no roles or permissions, so the UI cannot hide actions up front. It shows each action and turns a 403 into a clear "you don't have permission" message. See gap G1 |
| Lists | Return a **plain JSON array**. Paging is `limit` (1–100, default 50) and `offset`. No total count | Server-side paging with Previous/Next only: request `limit + 1` rows; an extra row means there's a next page. No "page X of Y" (gap G2) |
| Sorting | Each list has one fixed server order (newest first; customers and products by name). No sort parameter | Column sorting is turned off on server-paged tables, because sorting only the visible page would mislead (gap G3) |
| Search | Only `customers`, `suppliers` and `products` accept `q` | Search box appears only where `q` exists |
| Money and quantities | Pydantic `Decimal` values arrive as **strings**, e.g. `"125.50"` | Parsed with `Number()` for display and totals; sent back as strings with 2 decimals (money) or 3 decimals (quantity) |
| Errors | `{"detail": "..."}` with 404, 409 (rule broken, e.g. "Only draft quotations can be edited.") and 422 (validation) | `ApiError.message` shows the server's `detail` in a toast or inline alert |

## 1. Sales

### Endpoints

| Screen need | Method and URL | Body or query | Permission |
|---|---|---|---|
| List customers | `GET /customers` | `q`, `is_active`, `limit`, `offset` | signed in |
| Customer | `GET /customers/{id}` | | signed in |
| Create customer | `POST /customers` | `CustomerInput` | `customers:create` |
| Edit customer | `PUT /customers/{id}` | full `CustomerInput` | `customers:update` |
| Deactivate customer | `PATCH /customers/{id}/deactivate` | | `customers:deactivate` |
| Delete customer | `DELETE /customers/{id}` | a **soft delete**, identical to deactivate | `customers:deactivate` |
| List quotations | `GET /quotations` | `customer_id`, `status`, `limit`, `offset` | signed in |
| Quotation | `GET /quotations/{id}` | | signed in |
| Create quotation | `POST /quotations` | `{customer_id, valid_until?, notes?, lines:[{product_id, quantity, unit_price}]}` | `quotations:create` |
| Edit quotation | `PUT /quotations/{id}` | same as create; **draft only** | `quotations:update` |
| Change status | `PATCH /quotations/{id}/status` | `{status}`: draft→sent; sent→accepted, rejected or expired | `quotations:change_status` |
| Convert to order | `POST /quotations/{id}/convert` | accepted and not expired; once only | `quotations:convert` + `sales_orders:create` |
| List orders | `GET /sales-orders` | `customer_id`, `status`, `limit`, `offset` | signed in |
| Order | `GET /sales-orders/{id}` | includes `quotation_id` | signed in |
| Confirm order | `PATCH /sales-orders/{id}/status` | `{status:"confirmed"}` from pending | `sales_orders:change_status` |
| Fulfil order | `POST /sales-orders/{id}/fulfil` | confirmed only; takes **all** lines out of stock | `sales_orders:fulfil` |
| Cancel order | `POST /sales-orders/{id}/cancel` | invoice must be cancelled first; reverses stock if fulfilled | `sales_orders:cancel` |
| List invoices | `GET /invoices` | `customer_id`, `status`, `limit`, `offset` | `invoices:read` |
| Invoice | `GET /invoices/{id}` | | `invoices:read` |
| Invoice from order | `POST /invoices/from-sales-order/{order_id}` | `{invoice_date?, due_date}`; order must be completed; one per order | `invoices:create` |
| Issue invoice | `POST /invoices/{id}/issue` | draft only | `invoices:issue` |
| Cancel invoice | `POST /invoices/{id}/cancel` | unpaid draft or issued only | `invoices:cancel` |
| Invoice payments | `GET /invoices/{id}/payments` | | `payments:read` |
| Record payment | `POST /invoices/{id}/payments` | `{amount, payment_date, reference?}` + `Idempotency-Key` header; issued or partly paid; amount ≤ outstanding | `payments:create` |
| All payments | `GET /payments` | `invoice_id`, `limit`, `offset` | `payments:read` |
| Product picker | `GET /products` | `q`, `is_active=true`, `limit` | signed in |

### Screens

- **`/sales`**: overview with open quotations, orders to fulfil, unpaid invoices, and links to each list.
- **`/sales/customers`**: search, active/inactive filter, server paging, column visibility, row actions (view, edit, deactivate) and bulk deactivate. Create and edit open in a side drawer.
- **`/sales/customers/[id]`**: profile, outstanding balance (sum of open invoices), and the customer's quotations, orders and invoices.
- **`/sales/quotations`** with a status filter. **`/sales/quotations/new`** and **`/sales/quotations/[id]/edit`** use a line-item editor with automatic totals. **`/sales/quotations/[id]`** shows status actions, "Convert to order" and a print view.
- **`/sales/orders`** with a status filter. **`/sales/orders/[id]`** offers Confirm, Fulfil, Cancel and "Create invoice", and links back to the quotation.
- **`/sales/invoices`** with a status filter, including a derived **Overdue** status. **`/sales/invoices/[id]`** offers Issue, Cancel and "Record payment", lists the payment history, and has a print view.

Status labels shown to users: order `pending` → **Draft**, `confirmed` → **Confirmed**, `completed` → **Fulfilled**, `cancelled` → **Cancelled**. Invoice `issued` → **Unpaid**, `partially_paid` → **Partly paid**, `paid` → **Paid**. **Overdue** means `due_date` has passed and money is still outstanding.

### Gaps in the Sales backend

| # | Requested | Backend today | Frontend handling |
|---|---|---|---|
| S1 | Line discount and tax | Lines only have `quantity` and `unit_price` | Not shown. No fake discount or tax columns. Needs backend fields |
| S2 | Partial delivery | `fulfil` ships the whole order at once | One "Fulfil order" action. Partial delivery needs a backend endpoint |
| S3 | Product prices | Products have no price | Unit price is typed in on each line |
| S4 | Quotation PDF | No PDF endpoint | Print-friendly page; the browser's "Save as PDF" makes the PDF |
| S5 | Customer balance | No balance field | Computed from the customer's open invoices (first 100) |
| S6 | Delete and reactivate customers | `DELETE` only deactivates; nothing reactivates a customer | One honest **Deactivate** action; no separate Delete button |
| S7 | Sales overview figures | `GET /reports/sales` exists; wired in step 7 | Overview cards count from the lists for now |

## 2. Purchasing

Endpoints: `GET/POST/PUT /suppliers`, `PATCH /suppliers/{id}/deactivate`, `DELETE /suppliers/{id}`. `GET/POST/PUT /purchase-orders`, plus `POST /purchase-orders/{id}/submit`, `/approve`, `/cancel` and `/receive`. `GET /goods-receipts[/{id}]`. `GET/POST /supplier-bills`, plus `POST /supplier-bills/{id}/issue` and `/cancel`. `GET/POST /supplier-bills/{id}/payments`. `GET /supplier-payments[/{id}]`.

Screens: suppliers, purchase orders (draft → submitted → approved → received), goods received (updates stock), supplier bills and payments.

Gap: **P1, purchase requests.** There are no endpoints for them, so that screen uses a typed mock marked `TODO(backend)`.

## 3. Inventory

Endpoints: `/product-categories`, `/units` and `/products` (full CRUD). `GET /inventory/balances[/{product_id}]`. `POST /inventory/stock-in` and `/inventory/stock-out`. `GET /inventory/transactions[/{id}]`. `GET /reports/inventory` (includes low stock against `reorder_level`).

Gaps: **I1, warehouses**, have no backend model: stock is one company-wide balance. **I2, transfer and adjust movements** have no endpoints; only stock-in and stock-out exist. Both use typed mocks marked `TODO(backend)`.

## 4. Finance and accounting

Endpoints: receivables via `GET /reports/accounts-receivable`, payables via `GET /reports/accounts-payable`, plus the invoice, payment, bill and supplier-payment endpoints above.

Gap: **F1.** There is no general ledger at all: no chart of accounts, journal entries, bank accounts, expenses, P&L or balance sheet. Those screens use typed mocks marked `TODO(backend)`. Receivables and payables are real.

## 5. HR

Gap: **H1.** There are no HR endpoints, for employees, departments, attendance, leave or payroll. The whole module uses typed mocks marked `TODO(backend)`.

## 6. Projects

Gap: **J1.** There are no project endpoints. The whole module uses typed mocks marked `TODO(backend)`.

## 7. Reports and analytics

Endpoints, each with a date range: `GET /reports/sales`, `/reports/purchases`, `/reports/accounts-receivable`, `/reports/accounts-payable`, `/reports/inventory` and `/reports/dashboard`. Charts use Recharts through the existing `components/charts`; CSV export happens in the browser, and PDF through a print view.

## 8. Dashboard

The dashboard switches from demo numbers to `GET /reports/dashboard`. The dashboard's "New sales order" dialog currently fakes saving; it is replaced by a link to the new quotation screen.

## Cross-cutting gaps

| # | Gap | Effect |
|---|---|---|
| G1 | No "my permissions" endpoint | Actions can't be hidden by role in advance. Recommended: add `permission_codes` to `GET /auth/me` |
| G2 | Lists have no total count | Paging is Previous/Next only. Recommended: return `X-Total-Count` |
| G3 | Lists have no sort parameter | Server-paged tables can't be sorted. Recommended: add `sort` and `order` |
