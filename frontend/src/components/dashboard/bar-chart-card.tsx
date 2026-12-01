"use client";
import useSWR from "swr";
import { useEffect, useState } from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { fetcher } from "@/lib/api";
import { labelFor } from "@/lib/labels";
import type { BreakdownRow } from "@/lib/types";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { useCssVars } from "./use-css-var";

type Props = { by: string; title: string; unit?: string; emptyText: string; orientation?: "horizontal" | "columns"; hideZero?: boolean };

function ChartTooltip({ active, payload, unit }: { active?: boolean; payload?: { payload: { label: string; count: number } }[]; unit: string }) {
  if (!active || !payload?.length) return null;
  const p = payload[0].payload;
  return (
    <div className="rounded-lg border border-border bg-surface px-3 py-2 text-xs shadow-sm">
      <p className="font-medium">{p.label}</p>
      <p className="text-muted">{p.count.toLocaleString()} {unit}</p>
    </div>
  );
}

export function BarChartCard({ by, title, unit = "jobs", emptyText, orientation = "horizontal", hideZero }: Props) {
  const { data, error, isLoading } = useSWR<BreakdownRow[]>(`/stats/breakdown?by=${by}`, fetcher);
  const [table, setTable] = useState(false);
  const [narrow, setNarrow] = useState(false);
  useEffect(() => {
    const mq = window.matchMedia("(max-width: 480px)");
    const on = () => setNarrow(mq.matches);
    on();
    mq.addEventListener("change", on);
    return () => mq.removeEventListener("change", on);
  }, []);
  const c = useCssVars(["primary", "muted", "border", "surface-2"] as const);

  const rows = (data ?? [])
    .filter((r) => !hideZero || r.count > 0)
    .map((r) => ({
      ...r,
      label: by === "posted" ? new Date(r.key + "T00:00:00").toLocaleDateString(undefined, { month: "short", day: "numeric" }) : labelFor(by, r.key),
    }));
  const total = rows.reduce((a, r) => a + r.count, 0);
  const empty = !isLoading && !error && total === 0;
  const height = orientation === "horizontal" ? Math.max(160, rows.length * 30 + 24) : 220;

  return (
    <Card>
      <CardHeader>
        <CardTitle>{title}</CardTitle>
        {!empty && data && (
          <button className="text-xs text-primary" onClick={() => setTable((t) => !t)} aria-pressed={table}>{table ? "Show chart" : "Show table"}</button>
        )}
      </CardHeader>
      <CardContent>
        {error && <p className="text-sm text-danger">Couldn&apos;t load this chart.</p>}
        {isLoading && <div className="h-40 animate-pulse rounded-lg bg-surface-2" />}
        {empty && <p className="grid h-32 place-items-center rounded-lg border border-dashed border-border px-4 text-center text-sm text-muted">{emptyText}</p>}
        {!empty && data && table && (
          <table className="w-full text-sm">
            <thead><tr className="text-left text-xs text-muted"><th className="py-1 font-medium">{by === "posted" ? "Date" : "Group"}</th><th className="py-1 text-right font-medium">Count</th></tr></thead>
            <tbody>{rows.map((r) => <tr key={r.key} className="border-t border-border"><td className="py-1.5">{r.label}</td><td className="py-1.5 text-right tabular-nums">{r.count.toLocaleString()}</td></tr>)}</tbody>
          </table>
        )}
        {!empty && data && !table && (
          <div style={{ height }} role="img" aria-label={`${title}: ${rows.filter((r) => r.count).map((r) => `${r.label} ${r.count}`).join(", ")}`}>
            <ResponsiveContainer width="100%" height="100%">
              {orientation === "horizontal" ? (
                <BarChart data={rows} layout="vertical" margin={{ top: 0, right: 16, bottom: 0, left: 0 }} barCategoryGap={4}>
                  <CartesianGrid horizontal={false} stroke={c.border} />
                  <XAxis type="number" allowDecimals={false} tick={{ fontSize: 11, fill: c.muted }} axisLine={false} tickLine={false} />
                  <YAxis type="category" dataKey="label" width={narrow ? 110 : 150} tick={{ fontSize: 12, fill: c.muted }} axisLine={false} tickLine={false} interval={0} />
                  <Tooltip cursor={{ fill: c["surface-2"] }} content={<ChartTooltip unit={unit} />} />
                  <Bar dataKey="count" fill={c.primary} radius={[0, 4, 4, 0]} maxBarSize={22} isAnimationActive={false} />
                </BarChart>
              ) : (
                <BarChart data={rows} margin={{ top: 4, right: 4, bottom: 0, left: -20 }} barCategoryGap={2}>
                  <CartesianGrid vertical={false} stroke={c.border} />
                  <XAxis dataKey="label" tick={{ fontSize: 11, fill: c.muted }} axisLine={false} tickLine={false} interval={6} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: c.muted }} axisLine={false} tickLine={false} />
                  <Tooltip cursor={{ fill: c["surface-2"] }} content={<ChartTooltip unit={unit} />} />
                  <Bar dataKey="count" fill={c.primary} radius={[4, 4, 0, 0]} isAnimationActive={false} />
                </BarChart>
              )}
            </ResponsiveContainer>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
