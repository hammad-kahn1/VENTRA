"use client";

import { Check, ChevronsUpDown, Search } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { useDebouncedValue } from "@/hooks/use-debounced-value";
import { cn } from "@/lib/utils";

import { useProductSearch } from "../../api";
import { ProductName } from "../names";

interface ProductPickerProps {
  id?: string;
  value: string;
  onChange: (productId: string) => void;
  onBlur?: () => void;
  invalid?: boolean;
  describedBy?: string;
  label: string;
}

/** Searchable product picker: searches active products by SKU or name on the server. */
export function ProductPicker({ id, value, onChange, onBlur, invalid, describedBy, label }: ProductPickerProps) {
  const [open, setOpen] = useState(false);
  const [search, setSearch] = useState("");
  const debounced = useDebouncedValue(search, 250);
  const products = useProductSearch(debounced);

  return (
    <Popover
      open={open}
      onOpenChange={(next) => {
        setOpen(next);
        if (!next) onBlur?.();
      }}
    >
      <PopoverTrigger asChild>
        <Button
          id={id}
          type="button"
          variant="outline"
          role="combobox"
          aria-expanded={open}
          aria-label={label}
          aria-invalid={invalid || undefined}
          aria-describedby={describedBy}
          className={cn(
            "w-full justify-between font-normal",
            invalid && "border-danger",
            !value && "text-muted-foreground",
          )}
        >
          <span className="truncate">{value ? <ProductName id={value} /> : "Choose a product…"}</span>
          <ChevronsUpDown className="opacity-50" aria-hidden />
        </Button>
      </PopoverTrigger>
      <PopoverContent align="start" className="w-[min(90vw,22rem)] p-0">
        <div className="relative border-b border-border p-2">
          <Search className="pointer-events-none absolute left-4 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" aria-hidden />
          <Input
            autoFocus
            type="search"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="Search by SKU or name…"
            aria-label="Search products"
            className="pl-8"
          />
        </div>
        <div role="listbox" aria-label="Products" className="max-h-64 overflow-y-auto p-1">
          {products.isPending ? (
            <p className="px-3 py-6 text-center text-sm text-muted-foreground">Loading products…</p>
          ) : products.isError ? (
            <p className="px-3 py-6 text-center text-sm text-danger">Products couldn&apos;t be loaded.</p>
          ) : products.data.length === 0 ? (
            <p className="px-3 py-6 text-center text-sm text-muted-foreground">
              {debounced ? "No active products match." : "No active products yet. Add them under Inventory."}
            </p>
          ) : (
            products.data.map((product) => (
              <button
                key={product.id}
                type="button"
                role="option"
                aria-selected={product.id === value}
                onClick={() => {
                  onChange(product.id);
                  setOpen(false);
                  onBlur?.();
                }}
                className="flex w-full items-center gap-2 rounded-md px-2.5 py-2 text-left text-sm hover:bg-muted focus-visible:bg-muted focus-visible:outline-none"
              >
                <Check className={cn("size-4 shrink-0 text-primary", product.id !== value && "invisible")} aria-hidden />
                <span className="min-w-0 flex-1">
                  <span className="block truncate font-medium">{product.name}</span>
                  <span className="block text-xs text-muted-foreground">{product.sku}</span>
                </span>
              </button>
            ))
          )}
        </div>
      </PopoverContent>
    </Popover>
  );
}
