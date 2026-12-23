"use client";

import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

import type { FieldControlProps } from "./form-field";

const NONE = "__none__";

interface RecordSelectProps {
  value: string;
  onChange: (value: string) => void;
  options: { value: string; label: string }[];
  placeholder?: string;
  /** Offer an explicit empty choice, e.g. "No department". */
  noneLabel?: string;
  disabled?: boolean;
  control?: FieldControlProps;
  className?: string;
}

/** A Select for choosing a related record, with an optional "none" choice. */
export function RecordSelect({
  value,
  onChange,
  options,
  placeholder = "Choose…",
  noneLabel,
  disabled,
  control,
  className,
}: RecordSelectProps) {
  return (
    <Select
      value={value === "" && noneLabel ? NONE : value}
      onValueChange={(next) => onChange(next === NONE ? "" : next)}
      disabled={disabled}
    >
      <SelectTrigger className={className} {...control}>
        <SelectValue placeholder={placeholder} />
      </SelectTrigger>
      <SelectContent>
        {noneLabel ? <SelectItem value={NONE}>{noneLabel}</SelectItem> : null}
        {options.map((option) => (
          <SelectItem key={option.value} value={option.value}>
            {option.label}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}
