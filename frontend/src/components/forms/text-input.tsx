"use client";

import { Controller, type Control, type FieldValues, type Path } from "react-hook-form";

import { Input } from "@/components/ui/input";

import { FormField } from "./form-field";

interface TextInputProps<T extends FieldValues>
  extends Omit<React.ComponentProps<typeof Input>, "name" | "id" | "value" | "onChange" | "onBlur"> {
  control: Control<T>;
  name: Path<T>;
  label: string;
  hint?: string;
  required?: boolean;
  className?: string;
}

export function TextInput<T extends FieldValues>({
  control,
  name,
  label,
  hint,
  required,
  className,
  ...inputProps
}: TextInputProps<T>) {
  return (
    <Controller
      control={control}
      name={name}
      render={({ field, fieldState }) => (
        <FormField label={label} hint={hint} required={required} error={fieldState.error?.message} className={className}>
          {(controlProps) => (
            <Input
              {...inputProps}
              {...controlProps}
              name={field.name}
              ref={field.ref}
              value={field.value ?? ""}
              onChange={field.onChange}
              onBlur={field.onBlur}
            />
          )}
        </FormField>
      )}
    />
  );
}
