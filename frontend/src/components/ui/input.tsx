import {
  forwardRef,
  type InputHTMLAttributes,
  type SelectHTMLAttributes,
  type TextareaHTMLAttributes,
} from "react";

import { cn } from "@/lib/cn";

const fieldClass =
  "w-full rounded-md border border-border bg-surface px-3 text-sm text-foreground shadow-sm placeholder:text-muted-foreground disabled:opacity-60 aria-[invalid=true]:border-danger";

/** Single-line text input. */
export const Input = forwardRef<HTMLInputElement, InputHTMLAttributes<HTMLInputElement>>(
  ({ className, ...props }, ref) => (
    <input ref={ref} className={cn(fieldClass, "h-9", className)} {...props} />
  ),
);
Input.displayName = "Input";

/** Multi-line text input. */
export const Textarea = forwardRef<
  HTMLTextAreaElement,
  TextareaHTMLAttributes<HTMLTextAreaElement>
>(({ className, ...props }, ref) => (
  <textarea ref={ref} className={cn(fieldClass, "min-h-20 py-2", className)} {...props} />
));
Textarea.displayName = "Textarea";

/** Native select (accessible and keyboard-friendly by default). */
export const Select = forwardRef<HTMLSelectElement, SelectHTMLAttributes<HTMLSelectElement>>(
  ({ className, ...props }, ref) => (
    <select ref={ref} className={cn(fieldClass, "h-9 pr-8", className)} {...props} />
  ),
);
Select.displayName = "Select";
