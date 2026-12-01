"use client";
import { useTheme } from "next-themes";
import { useEffect, useState } from "react";

/** Resolve CSS custom properties to concrete colours for SVG charts, re-reading when the theme changes. */
export function useCssVars<T extends string>(names: readonly T[]): Record<T, string> {
  const { resolvedTheme } = useTheme();
  const [vals, setVals] = useState<Record<T, string>>(() => Object.fromEntries(names.map((n) => [n, "#888"])) as Record<T, string>);
  const key = names.join(",");
  useEffect(() => {
    const cs = getComputedStyle(document.documentElement);
    setVals(Object.fromEntries(key.split(",").map((n) => [n, cs.getPropertyValue(`--${n}`).trim() || "#888"])) as Record<T, string>);
  }, [resolvedTheme, key]);
  return vals;
}
