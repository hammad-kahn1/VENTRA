"use client";

import { AlertTriangle, ArrowDownToLine, ArrowUpFromLine, Boxes, Download, History, Package, PackageX, Pencil, Plus, Ruler, Tags, Trash2 } from "lucide-react";
import { useMemo, useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { useAuth } from "@/components/shared/auth-provider";
import { ConfirmDialog } from "@/components/shared/confirm-dialog";
import { DetailList, DetailPanel } from "@/components/shared/detail-panel";
import { EmptyState } from "@/components/shared/empty-state";
import { StatCard } from "@/components/shared/stat-card";
import { StatusBadge } from "@/components/shared/status-badge";
import { DataTable } from "@/components/tables/data-table";
import { dataTableColumnHelper } from "@/components/tables/table-features";
import { Button } from "@/components/ui/button";
import { toast } from "@/components/ui/sonner";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useAction } from "@/hooks/use-action";
import { apiFetch } from "@/lib/api/client";
import {
  keys,
  useCategories,
  useInvalidate,
  useInventoryBalances,
  useInventoryTransactions,
  useProducts,
  useUnits,
} from "@/lib/api/resources";
import type { InventoryTransaction, Product, ProductCategory, Unit } from "@/lib/api/types";
import { addDaysIso, downloadCsv, formatDateTime, formatQuantity, humanize, todayIso } from "@/lib/utils";

import { CategoryFormDialog, UnitFormDialog } from "./catalog-dialogs";
import { ProductFormDialog } from "./product-form-dialog";
import { StockMovementDialog, type MovementType } from "./stock-movement-dialog";

type StockLevel = "In stock" | "Low stock" | "Out of stock" | "Not tracked";

type ProductRow = Product & {
  category_name: string;
  unit_name: string;
  on_hand: number | null;
  stock_level: StockLevel;
};

type MovementRow = InventoryTransaction & { product_label: string };

const TYPE_LABELS: Record<Product["product_type"], string> = {
  inventory: "Stocked item",
  non_inventory: "Non-stocked item",
  service: "Service",
};

function stockLevel(product: Product, onHand: number): StockLevel {
  if (!product.tracks_inventory) return "Not tracked";
  if (onHand <= 0) return "Out of stock";
  if (product.reorder_level !== null && onHand <= Number(product.reorder_level)) return "Low stock";
  return "In stock";
}

const stockHelper = dataTableColumnHelper<ProductRow>();
const productHelper = dataTableColumnHelper<ProductRow>();
const movementHelper = dataTableColumnHelper<MovementRow>();
const categoryHelper = dataTableColumnHelper<ProductCategory>();
const unitHelper = dataTableColumnHelper<Unit>();

const activeColumn = <T extends { is_active: boolean }>(helper: ReturnType<typeof dataTableColumnHelper<T>>) =>
  helper.accessor((row) => (row.is_active ? "true" : "false"), {
    id: "is_active",
    header: "Status",
    cell: (info) => <StatusBadge status={info.getValue() === "true" ? "Active" : "Inactive"} />,
    filterFn: "equalsString",
  });

const stockColumns = stockHelper.columns([
  stockHelper.accessor("sku", { header: "SKU", cell: (info) => <span className="font-medium text-foreground">{info.getValue()}</span> }),
  stockHelper.accessor("name", { header: "Product" }),
  stockHelper.accessor("category_name", { header: "Category" }),
  stockHelper.accessor((row) => row.on_hand ?? 0, { id: "on_hand", header: "On hand", cell: (info) => `${formatQuantity(info.getValue())} ${info.row.original.unit_name}`, meta: { align: "right" } }),
  stockHelper.accessor((row) => (row.reorder_level === null ? -1 : Number(row.reorder_level)), {
    id: "reorder_level",
    header: "Reorder at",
    cell: (info) => (info.getValue() < 0 ? "—" : formatQuantity(info.getValue())),
    meta: { align: "right" },
  }),
  stockHelper.accessor("stock_level", { header: "Level", cell: (info) => <StatusBadge status={info.getValue()} />, filterFn: "equalsString" }),
]);

const productColumns = productHelper.columns([
  productHelper.accessor("sku", { header: "SKU", cell: (info) => <span className="font-medium text-foreground">{info.getValue()}</span> }),
  productHelper.accessor("name", { header: "Name" }),
  productHelper.accessor((row) => TYPE_LABELS[row.product_type], { id: "product_type", header: "Type", filterFn: "equalsString" }),
  productHelper.accessor("category_name", { header: "Category" }),
  productHelper.accessor("unit_name", { header: "Unit" }),
  activeColumn(productHelper),
]);

const movementColumns = movementHelper.columns([
  movementHelper.accessor("transaction_date", { header: "Date", cell: (info) => formatDateTime(info.getValue()) }),
  movementHelper.accessor("product_label", { header: "Product", cell: (info) => <span className="font-medium text-foreground">{info.getValue()}</span> }),
  movementHelper.accessor((row) => (row.transaction_type === "stock_in" ? "Stock in" : "Stock out"), {
    id: "transaction_type",
    header: "Movement",
    cell: (info) => <StatusBadge status={info.getValue()} tone={info.getValue() === "Stock in" ? "success" : "warning"} />,
    filterFn: "equalsString",
  }),
  movementHelper.accessor((row) => (row.transaction_type === "stock_in" ? 1 : -1) * Number(row.quantity), {
    id: "quantity",
    header: "Quantity",
    cell: (info) => <span className="tabular-nums">{info.getValue() > 0 ? "+" : "−"}{formatQuantity(Math.abs(info.getValue()))}</span>,
    meta: { align: "right" },
  }),
  movementHelper.accessor("reference", { header: "Reference", cell: (info) => info.getValue() || "—" }),
  movementHelper.accessor((row) => (row.sales_order_id ? "Sales fulfilment" : row.notes || "—"), { id: "notes", header: "Notes" }),
]);

type RowActions<T> = { onEdit?: (row: T) => void; onDelete?: (row: T) => void };

function actionsColumn<T extends { name: string }>(helper: ReturnType<typeof dataTableColumnHelper<T>>, actions: RowActions<T>) {
  return helper.display({
    id: "actions",
    header: () => <span className="sr-only">Actions</span>,
    cell: (info) => (
      <span className="flex justify-end gap-1">
        {actions.onEdit ? (
          <Button size="sm" variant="ghost" aria-label={`Edit ${info.row.original.name}`} onClick={(event) => { event.stopPropagation(); actions.onEdit?.(info.row.original); }}>
            <Pencil aria-hidden />
          </Button>
        ) : null}
        {actions.onDelete ? (
          <Button size="sm" variant="ghost" className="text-danger" aria-label={`Delete ${info.row.original.name}`} onClick={(event) => { event.stopPropagation(); actions.onDelete?.(info.row.original); }}>
            <Trash2 aria-hidden />
          </Button>
        ) : null}
      </span>
    ),
    meta: { align: "right" },
  });
}

const categoryColumns = (actions: RowActions<ProductCategory>) =>
  categoryHelper.columns([
    categoryHelper.accessor("name", { header: "Category", cell: (info) => <span className="font-medium text-foreground">{info.getValue()}</span> }),
    categoryHelper.accessor("description", { header: "Description", cell: (info) => info.getValue() || "—" }),
    activeColumn(categoryHelper),
    ...(actions.onEdit || actions.onDelete ? [actionsColumn(categoryHelper, actions)] : []),
  ]);

const unitColumns = (actions: RowActions<Unit>) =>
  unitHelper.columns([
    unitHelper.accessor("code", { header: "Code", cell: (info) => <span className="font-medium text-foreground">{info.getValue()}</span> }),
    unitHelper.accessor("name", { header: "Name" }),
    unitHelper.accessor("symbol", { header: "Symbol", cell: (info) => info.getValue() || "—" }),
    activeColumn(unitHelper),
    ...(actions.onEdit || actions.onDelete ? [actionsColumn(unitHelper, actions)] : []),
  ]);

const activeFilter = { columnId: "is_active", label: "Status", options: [{ label: "Active", value: "true" }, { label: "Inactive", value: "false" }] };

type InventoryTab = "stock" | "products" | "movements" | "setup";
type Editing =
  | { kind: "product"; record: Product | null }
  | { kind: "category"; record: ProductCategory | null }
  | { kind: "unit"; record: Unit | null }
  | null;

export function InventoryView() {
  const { can } = useAuth();
  const invalidate = useInvalidate();
  const canReadStock = can("inventory:read");
  const [tab, setTab] = useState<InventoryTab>(canReadStock ? "stock" : "products");
  const [editing, setEditing] = useState<Editing>(null);
  const [movement, setMovement] = useState<{ type: MovementType; productId?: string } | null>(null);
  const [selectedProductId, setSelectedProductId] = useState<string | null>(null);
  const [deleting, setDeleting] = useState<{ kind: "category" | "unit"; record: ProductCategory | Unit } | null>(null);
  const { run } = useAction();

  const productsQuery = useProducts();
  const categoriesQuery = useCategories();
  const unitsQuery = useUnits();
  const balancesQuery = useInventoryBalances();
  const transactionsQuery = useInventoryTransactions();

  const categoryNames = useMemo(() => new Map((categoriesQuery.data ?? []).map((row) => [row.id, row.name])), [categoriesQuery.data]);
  const unitNames = useMemo(() => new Map((unitsQuery.data ?? []).map((row) => [row.id, row.symbol || row.code])), [unitsQuery.data]);
  const onHandById = useMemo(
    () => new Map((balancesQuery.data ?? []).map((row) => [row.product_id, Number(row.quantity)])),
    [balancesQuery.data],
  );
  const products = useMemo<ProductRow[]>(
    () =>
      (productsQuery.data ?? []).map((row) => {
        const onHand = row.tracks_inventory && canReadStock ? onHandById.get(row.id) ?? 0 : null;
        return {
          ...row,
          category_name: row.category_id ? categoryNames.get(row.category_id) ?? "—" : "—",
          unit_name: unitNames.get(row.unit_id) ?? "",
          on_hand: onHand,
          stock_level: stockLevel(row, onHand ?? 0),
        };
      }),
    [productsQuery.data, categoryNames, unitNames, onHandById, canReadStock],
  );
  const stocked = products.filter((row) => row.tracks_inventory);
  const productLabels = useMemo(() => new Map(products.map((row) => [row.id, `${row.sku} · ${row.name}`])), [products]);
  const movements = useMemo<MovementRow[]>(
    () => (transactionsQuery.data ?? []).map((row) => ({ ...row, product_label: productLabels.get(row.product_id) ?? "Product" })),
    [transactionsQuery.data, productLabels],
  );
  const monthAgo = addDaysIso(todayIso(), -30);
  const canEditCategory = can("product_categories:update");
  const canDeleteCategory = can("product_categories:delete");
  const canEditUnit = can("units:update");
  const canDeleteUnit = can("units:delete");
  const categoryTableColumns = useMemo(
    () =>
      categoryColumns({
        onEdit: canEditCategory ? (record) => setEditing({ kind: "category", record }) : undefined,
        onDelete: canDeleteCategory ? (record) => setDeleting({ kind: "category", record }) : undefined,
      }),
    [canEditCategory, canDeleteCategory],
  );
  const unitTableColumns = useMemo(
    () =>
      unitColumns({
        onEdit: canEditUnit ? (record) => setEditing({ kind: "unit", record }) : undefined,
        onDelete: canDeleteUnit ? (record) => setDeleting({ kind: "unit", record }) : undefined,
      }),
    [canEditUnit, canDeleteUnit],
  );

  async function deleteRecord() {
    if (!deleting) return;
    const isCategory = deleting.kind === "category";
    const ok = await run(
      () => apiFetch(`${isCategory ? "product-categories" : "units"}/${deleting.record.id}`, { method: "DELETE" }),
      {
        success: isCategory ? "Category deleted" : "Unit deleted",
        description: deleting.record.name,
        error: isCategory ? "The category could not be deleted" : "The unit could not be deleted",
      },
    );
    if (!ok) throw new Error("not deleted");
    await invalidate(isCategory ? keys.categories : keys.units);
  }

  const movementSaved = (transaction: InventoryTransaction) => {
    void invalidate(keys.balances, keys.transactions, keys.dashboard, keys.reports);
    toast.success(transaction.transaction_type === "stock_in" ? "Stock added" : "Stock removed", {
      description: `${formatQuantity(transaction.quantity)} × ${productLabels.get(transaction.product_id) ?? "product"}`,
    });
    setMovement(null);
  };

  return (
    <>
      <PageHeader
        title="Inventory"
        description="Keep the product catalog, watch stock levels and record stock movements."
        breadcrumbs={[{ label: "Home", href: "/dashboard" }, { label: "Inventory" }]}
        actions={
          <>
            {can("inventory:stock_out") ? (
              <Button variant="outline" onClick={() => setMovement({ type: "stock_out" })}><ArrowUpFromLine aria-hidden /> Stock out</Button>
            ) : null}
            {can("inventory:stock_in") ? (
              <Button variant="outline" onClick={() => setMovement({ type: "stock_in" })}><ArrowDownToLine aria-hidden /> Stock in</Button>
            ) : null}
            {can("products:create") ? (
              <Button onClick={() => setEditing({ kind: "product", record: null })}><Plus aria-hidden /> Add product</Button>
            ) : null}
          </>
        }
      />
      {canReadStock ? (
        <div className="mb-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <StatCard label="Stock-tracked products" value={String(stocked.length)} icon={Boxes} />
          <StatCard label="Low stock" value={String(stocked.filter((row) => row.stock_level === "Low stock").length)} icon={AlertTriangle} />
          <StatCard label="Out of stock" value={String(stocked.filter((row) => row.stock_level === "Out of stock").length)} icon={PackageX} />
          <StatCard label="Movements, last 30 days" value={String(movements.filter((row) => row.transaction_date.slice(0, 10) >= monthAgo).length)} icon={History} />
        </div>
      ) : null}
      <Tabs value={tab} onValueChange={(value) => setTab(value as InventoryTab)}>
        <TabsList aria-label="Inventory records">
          {canReadStock ? <TabsTrigger value="stock">Stock levels</TabsTrigger> : null}
          <TabsTrigger value="products">Products <span className="text-xs text-muted-foreground">{products.length}</span></TabsTrigger>
          {canReadStock ? <TabsTrigger value="movements">Movements</TabsTrigger> : null}
          <TabsTrigger value="setup">Categories &amp; units</TabsTrigger>
        </TabsList>
        <TabsContent value="stock">
          <DataTable
            label="Stock levels"
            columns={stockColumns}
            data={stocked}
            isLoading={productsQuery.isPending || balancesQuery.isPending}
            error={productsQuery.error ?? balancesQuery.error}
            onRetry={() => void Promise.all([productsQuery.refetch(), balancesQuery.refetch()])}
            searchPlaceholder="Search SKUs or products…"
            filters={[{ columnId: "stock_level", label: "Level", options: ["In stock", "Low stock", "Out of stock"].map((value) => ({ value, label: value })) }]}
            initialSorting={[{ id: "sku", desc: false }]}
            onRowClick={(row) => setSelectedProductId(row.id)}
            getRowLabel={(row) => row.name}
            toolbarActions={
              <Button variant="outline" size="sm" disabled={!stocked.length} onClick={() => downloadCsv("stock-levels", [
                { header: "SKU", value: (row: ProductRow) => row.sku },
                { header: "Product", value: (row) => row.name },
                { header: "Category", value: (row) => row.category_name },
                { header: "On hand", value: (row) => row.on_hand ?? 0 },
                { header: "Unit", value: (row) => row.unit_name },
                { header: "Reorder level", value: (row) => row.reorder_level },
                { header: "Level", value: (row) => row.stock_level },
              ], stocked)}><Download aria-hidden /> Export</Button>
            }
            emptyState={<EmptyState icon={Boxes} title="No stock-tracked products" description="Add a stocked item with stock tracking turned on to see its level here." />}
          />
        </TabsContent>
        <TabsContent value="products">
          <DataTable
            label="Products"
            columns={productColumns}
            data={products}
            isLoading={productsQuery.isPending}
            error={productsQuery.error}
            onRetry={() => void productsQuery.refetch()}
            searchPlaceholder="Search products…"
            filters={[
              { columnId: "product_type", label: "Type", options: Object.values(TYPE_LABELS).map((value) => ({ value, label: value })) },
              activeFilter,
            ]}
            initialSorting={[{ id: "sku", desc: false }]}
            onRowClick={(row) => setSelectedProductId(row.id)}
            getRowLabel={(row) => row.name}
            toolbarActions={
              <Button variant="outline" size="sm" disabled={!products.length} onClick={() => downloadCsv("products", [
                { header: "SKU", value: (row: ProductRow) => row.sku },
                { header: "Name", value: (row) => row.name },
                { header: "Type", value: (row) => TYPE_LABELS[row.product_type] },
                { header: "Category", value: (row) => row.category_name },
                { header: "Unit", value: (row) => row.unit_name },
                { header: "Tracks stock", value: (row) => (row.tracks_inventory ? "Yes" : "No") },
                { header: "Active", value: (row) => (row.is_active ? "Yes" : "No") },
              ], products)}><Download aria-hidden /> Export</Button>
            }
            emptyState={<EmptyState icon={Package} title="No products yet" description="Add the goods and services you buy and sell." />}
          />
        </TabsContent>
        <TabsContent value="movements">
          <DataTable
            label="Stock movements"
            columns={movementColumns}
            data={movements}
            isLoading={transactionsQuery.isPending}
            error={transactionsQuery.error}
            onRetry={() => void transactionsQuery.refetch()}
            searchPlaceholder="Search products or references…"
            filters={[{ columnId: "transaction_type", label: "Movement", options: ["Stock in", "Stock out"].map((value) => ({ value, label: value })) }]}
            initialSorting={[{ id: "transaction_date", desc: true }]}
            onRowClick={(row) => setSelectedProductId(row.product_id)}
            getRowLabel={(row) => row.product_label}
            toolbarActions={
              <Button variant="outline" size="sm" disabled={!movements.length} onClick={() => downloadCsv("stock-movements", [
                { header: "Date", value: (row: MovementRow) => row.transaction_date },
                { header: "Product", value: (row) => row.product_label },
                { header: "Movement", value: (row) => humanize(row.transaction_type) },
                { header: "Quantity", value: (row) => row.quantity },
                { header: "Reference", value: (row) => row.reference },
                { header: "Notes", value: (row) => row.notes },
              ], movements)}><Download aria-hidden /> Export</Button>
            }
            emptyState={<EmptyState icon={History} title="No stock movements yet" description="Goods receipts, sales fulfilment and manual adjustments are listed here." />}
          />
        </TabsContent>
        <TabsContent value="setup">
          <div className="grid gap-6 xl:grid-cols-2">
            <section>
              <div className="mb-3 flex items-center justify-between gap-3">
                <h2 className="text-base font-semibold">Categories</h2>
                {can("product_categories:create") ? (
                  <Button size="sm" variant="outline" onClick={() => setEditing({ kind: "category", record: null })}><Tags aria-hidden /> Add category</Button>
                ) : null}
              </div>
              <DataTable
                label="Product categories"
                columns={categoryTableColumns}
                data={categoriesQuery.data}
                isLoading={categoriesQuery.isPending}
                error={categoriesQuery.error}
                onRetry={() => void categoriesQuery.refetch()}
                searchPlaceholder="Search categories…"
                filters={[activeFilter]}
                initialSorting={[{ id: "name", desc: false }]}
                getRowLabel={(row) => row.name}
                emptyState={<EmptyState icon={Tags} title="No categories" description="Categories are optional groups for products." />}
              />
            </section>
            <section>
              <div className="mb-3 flex items-center justify-between gap-3">
                <h2 className="text-base font-semibold">Units of measure</h2>
                {can("units:create") ? (
                  <Button size="sm" variant="outline" onClick={() => setEditing({ kind: "unit", record: null })}><Ruler aria-hidden /> Add unit</Button>
                ) : null}
              </div>
              <DataTable
                label="Units of measure"
                columns={unitTableColumns}
                data={unitsQuery.data}
                isLoading={unitsQuery.isPending}
                error={unitsQuery.error}
                onRetry={() => void unitsQuery.refetch()}
                searchPlaceholder="Search units…"
                filters={[activeFilter]}
                initialSorting={[{ id: "code", desc: false }]}
                getRowLabel={(row) => row.name}
                emptyState={<EmptyState icon={Ruler} title="No units" description="Every product needs a unit, such as each (EA) or kilogram (KG)." />}
              />
            </section>
          </div>
        </TabsContent>
      </Tabs>

      {editing?.kind === "product" ? (
        <ProductFormDialog
          open
          product={editing.record}
          categories={categoriesQuery.data ?? []}
          units={unitsQuery.data ?? []}
          onOpenChange={(open) => (open ? undefined : setEditing(null))}
          onSaved={(product) => {
            void invalidate(keys.products, keys.balances);
            toast.success(editing.record ? "Product saved" : "Product added", { description: `${product.sku} · ${product.name}` });
            setEditing(null);
          }}
        />
      ) : null}
      {editing?.kind === "category" ? (
        <CategoryFormDialog
          open
          category={editing.record}
          onOpenChange={(open) => (open ? undefined : setEditing(null))}
          onSaved={(category) => {
            void invalidate(keys.categories);
            toast.success(editing.record ? "Category saved" : "Category added", { description: category.name });
            setEditing(null);
          }}
        />
      ) : null}
      {editing?.kind === "unit" ? (
        <UnitFormDialog
          open
          unit={editing.record}
          onOpenChange={(open) => (open ? undefined : setEditing(null))}
          onSaved={(unit) => {
            void invalidate(keys.units);
            toast.success(editing.record ? "Unit saved" : "Unit added", { description: unit.name });
            setEditing(null);
          }}
        />
      ) : null}
      {movement ? (
        <StockMovementDialog
          open
          type={movement.type}
          products={productsQuery.data ?? []}
          onHand={(productId) => onHandById.get(productId) ?? 0}
          initialProductId={movement.productId}
          onOpenChange={(open) => (open ? undefined : setMovement(null))}
          onSaved={movementSaved}
        />
      ) : null}
      <ConfirmDialog
        open={deleting !== null}
        onOpenChange={(open) => (open ? undefined : setDeleting(null))}
        title={`Delete ${deleting?.record.name ?? "this record"}?`}
        description={
          deleting?.kind === "unit"
            ? "Units used by products cannot be deleted; mark them inactive instead."
            : "Products in this category keep working without a category."
        }
        confirmLabel="Delete"
        destructive
        onConfirm={deleteRecord}
      />
      <ProductDetail
        product={products.find((row) => row.id === selectedProductId) ?? null}
        movements={movements.filter((row) => row.product_id === selectedProductId)}
        onClose={() => setSelectedProductId(null)}
        onEdit={(product) => setEditing({ kind: "product", record: product })}
        onMove={(type, productId) => setMovement({ type, productId })}
      />
    </>
  );
}

function ProductDetail({
  product,
  movements,
  onClose,
  onEdit,
  onMove,
}: {
  product: ProductRow | null;
  movements: MovementRow[];
  onClose: () => void;
  onEdit: (product: Product) => void;
  onMove: (type: MovementType, productId: string) => void;
}) {
  const { can } = useAuth();
  const invalidate = useInvalidate();
  const { busy, run } = useAction();
  const [confirm, setConfirm] = useState(false);

  async function remove() {
    if (!product) return;
    const ok = await run(() => apiFetch(`products/${product.id}`, { method: "DELETE" }), {
      success: "Product deleted",
      description: product.name,
      error: "The product could not be deleted",
    });
    if (!ok) throw new Error("not deleted");
    onClose();
    await invalidate(keys.products, keys.balances);
  }

  return (
    <>
      <DetailPanel
        open={product !== null}
        onOpenChange={(open) => (open ? undefined : onClose())}
        title={product?.name ?? "Product"}
        description={product?.sku}
        meta={product ? (
          <span className="flex gap-2">
            <StatusBadge status={product.is_active ? "Active" : "Inactive"} />
            {product.tracks_inventory && product.on_hand !== null ? <StatusBadge status={product.stock_level} /> : null}
          </span>
        ) : null}
        footer={
          product ? (
            <>
              {can("products:delete") ? (
                <Button variant="outline" className="text-danger hover:bg-danger-soft" disabled={busy} onClick={() => setConfirm(true)}>Delete</Button>
              ) : null}
              {can("products:update") ? <Button variant="outline" onClick={() => onEdit(product)}>Edit</Button> : null}
              {product.tracks_inventory && product.is_active && can("inventory:stock_out") ? (
                <Button variant="outline" onClick={() => onMove("stock_out", product.id)}><ArrowUpFromLine aria-hidden /> Stock out</Button>
              ) : null}
              {product.tracks_inventory && product.is_active && can("inventory:stock_in") ? (
                <Button onClick={() => onMove("stock_in", product.id)}><ArrowDownToLine aria-hidden /> Stock in</Button>
              ) : null}
            </>
          ) : null
        }
      >
        {product ? (
          <>
            <DetailList items={[
              { label: "Type", value: TYPE_LABELS[product.product_type] },
              { label: "Category", value: product.category_name },
              { label: "Unit", value: product.unit_name || "—" },
              { label: "Tracks stock", value: product.tracks_inventory ? "Yes" : "No" },
              ...(product.on_hand !== null ? [{ label: "On hand", value: `${formatQuantity(product.on_hand)} ${product.unit_name}` }] : []),
              { label: "Reorder level", value: product.reorder_level === null ? "—" : formatQuantity(product.reorder_level) },
              { label: "Description", value: <span className="whitespace-pre-line">{product.description || "—"}</span> },
              { label: "Updated", value: formatDateTime(product.updated_at) },
            ]} />
            {product.tracks_inventory && can("inventory:read") ? (
              <section className="mt-6">
                <h3 className="mb-2 text-sm font-semibold">Recent movements</h3>
                {movements.length === 0 ? (
                  <p className="text-sm text-muted-foreground">No stock movements recorded.</p>
                ) : (
                  <ul className="divide-y divide-border rounded-lg border border-border text-sm">
                    {movements.slice(0, 15).map((row) => (
                      <li key={row.id} className="flex justify-between gap-3 px-3 py-2">
                        <span>
                          <span className="font-medium">{row.transaction_type === "stock_in" ? "Stock in" : "Stock out"}</span>
                          <span className="text-muted-foreground"> · {formatDateTime(row.transaction_date)}{row.reference ? ` · ${row.reference}` : ""}</span>
                        </span>
                        <span className="tabular-nums font-medium">{row.transaction_type === "stock_in" ? "+" : "−"}{formatQuantity(row.quantity)}</span>
                      </li>
                    ))}
                  </ul>
                )}
              </section>
            ) : null}
          </>
        ) : null}
      </DetailPanel>
      <ConfirmDialog
        open={confirm}
        onOpenChange={setConfirm}
        title={`Delete ${product?.name ?? "this product"}?`}
        description="Products with stock on hand or used on documents cannot be deleted; mark them inactive instead. This cannot be undone."
        confirmLabel="Delete product"
        destructive
        onConfirm={remove}
      />
    </>
  );
}
