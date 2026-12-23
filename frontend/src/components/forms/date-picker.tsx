"use client";

import { format } from "date-fns";
import { CalendarDays } from "lucide-react";
import { useState } from "react";
import { Controller, type Control, type FieldValues, type Path } from "react-hook-form";

import { Calendar } from "@/components/ui/calendar";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { cn } from "@/lib/utils";

import { FormField } from "./form-field";

interface DatePickerProps<T extends FieldValues> {
  control: Control<T>;
  name: Path<T>;
  label: string;
  placeholder?: string;
  hint?: string;
  required?: boolean;
  disabled?: boolean;
  className?: string;
}

/** Date field bound to a `Date | undefined` form value. */
export function DatePicker<T extends FieldValues>({
  control,
  name,
  label,
  placeholder = "Pick a date",
  hint,
  required,
  disabled,
  className,
}: DatePickerProps<T>) {
  const [open, setOpen] = useState(false);

  return (
    <Controller
      control={control}
      name={name}
      render={({ field, fieldState }) => {
        const value = field.value as Date | undefined;
        return (
          <FormField label={label} hint={hint} required={required} error={fieldState.error?.message} className={className}>
            {(controlProps) => (
              <Popover open={open} onOpenChange={setOpen}>
                <PopoverTrigger asChild>
                  <button
                    type="button"
                    ref={field.ref}
                    onBlur={field.onBlur}
                    disabled={disabled}
                    {...controlProps}
                    className={cn(
                      "flex h-9 w-full items-center gap-2 rounded-md border border-input bg-card px-3 text-left text-sm shadow-card transition-colors",
                      "focus-visible:border-primary focus-visible:outline-2 focus-visible:outline-offset-0 focus-visible:outline-ring/30",
                      "disabled:cursor-not-allowed disabled:opacity-60 aria-invalid:border-danger",
                      !value && "text-muted-foreground",
                    )}
                  >
                    <CalendarDays className="size-4 shrink-0 text-muted-foreground" aria-hidden />
                    <span className="flex-1 truncate">{value ? format(value, "d MMM yyyy") : placeholder}</span>
                  </button>
                </PopoverTrigger>
                <PopoverContent className="w-auto p-2">
                  <Calendar
                    mode="single"
                    selected={value}
                    defaultMonth={value}
                    onSelect={(date) => {
                      field.onChange(date);
                      setOpen(false);
                    }}
                    autoFocus
                  />
                </PopoverContent>
              </Popover>
            )}
          </FormField>
        );
      }}
    />
  );
}
