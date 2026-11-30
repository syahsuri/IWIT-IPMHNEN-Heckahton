import { formatCount } from "@/lib/format";

export interface TooltipRow {
  label: string;
  value: number | string;
  color?: string;
}

/** Shared hover card for Recharts. Text stays in text inks; color rides the swatch. */
export function ChartTooltipCard({ title, rows }: { title: string; rows: TooltipRow[] }) {
  return (
    <div className="min-w-36 rounded-md border bg-popover px-3 py-2 text-xs text-popover-foreground shadow-md">
      <p className="mb-1 font-medium">{title}</p>
      <ul className="space-y-0.5">
        {rows.map((row) => (
          <li key={row.label} className="flex items-center justify-between gap-4">
            <span className="flex items-center gap-1.5 text-muted-foreground">
              {row.color && <span aria-hidden className="size-2 rounded-[2px]" style={{ background: row.color }} />}
              {row.label}
            </span>
            <span className="tabular font-medium">{typeof row.value === "number" ? formatCount(row.value) : row.value}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

export const axisTick = { fill: "var(--chart-ink)", fontSize: 12 };

/** The subset of Recharts' tooltip content props these charts read. */
export interface TipProps {
  active?: boolean;
  label?: unknown;
  payload?: ReadonlyArray<{ payload?: unknown }>;
}
