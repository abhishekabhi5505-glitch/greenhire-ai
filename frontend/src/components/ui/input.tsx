import * as React from "react";
import { cn } from "@/lib/utils";

export const Input = React.forwardRef<HTMLInputElement, React.InputHTMLAttributes<HTMLInputElement>>(
  ({ className, ...p }, ref) => (
    <input ref={ref} className={cn(
      "h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm placeholder:text-muted",
      "focus:outline-none focus:ring-2 focus:ring-primary/30", className)} {...p} />
  ),
);
Input.displayName = "Input";
