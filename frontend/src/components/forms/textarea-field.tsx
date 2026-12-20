"use client";

import { Controller, type Control, type FieldValues, type Path } from "react-hook-form";

import { Textarea } from "@/components/ui/textarea";

import { FormField } from "./form-field";

interface TextareaFieldProps<T extends FieldValues>
  extends Omit<React.ComponentProps<typeof Textarea>, "name" | "id" | "value" | "onChange" | "onBlur"> {
  control: Control<T>;
  name: Path<T>;
  label: string;
  hint?: string;
  required?: boolean;
  className?: string;
}

export function TextareaField<T extends FieldValues>({
  control,
  name,
  label,
  hint,
  required,
  className,
  ...textareaProps
}: TextareaFieldProps<T>) {
  return (
    <Controller
      control={control}
      name={name}
      render={({ field, fieldState }) => (
        <FormField label={label} hint={hint} required={required} error={fieldState.error?.message} className={className}>
          {(controlProps) => (
            <Textarea
              {...textareaProps}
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
