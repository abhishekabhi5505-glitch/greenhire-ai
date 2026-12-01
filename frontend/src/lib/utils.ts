import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function formatDate(value?: string | null) {
  if (!value) return "Not disclosed";
  const d = new Date(value);
  return Number.isNaN(d.getTime()) ? "Not disclosed" : d.toLocaleDateString(undefined, { dateStyle: "medium" });
}
