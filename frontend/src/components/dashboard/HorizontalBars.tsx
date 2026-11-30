import { Bar, BarChart, LabelList, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { formatCount, formatPercent } from "@/lib/format";

import { ChartCard } from "./ChartCard";
import { ChartTooltipCard, axisTick, type TipProps } from "./ChartTooltip";
import { DataTable } from "./DataTable";

export interface BarRow {
  label: string;
  value: number;
}

const ROW_HEIGHT = 34;

/** Single-series horizontal bars (one hue for every bar), value at the tip. */
export function HorizontalBars({
  title,
  description,
  rows,
  valueLabel,
  emptyText,
  className,
}: {
  title: string;
  description?: string;
  rows: BarRow[];
  valueLabel: string;
  emptyText: string;
  className?: string;
}) {
  const total = rows.reduce((sum, r) => sum + r.value, 0);
  const height = rows.length * ROW_HEIGHT + 8;

  return (
    <ChartCard
      className={className}
      title={title}
      description={description}
      empty={total === 0 ? emptyText : undefined}
      chart={
        <ResponsiveContainer width="100%" height={height} initialDimension={{ width: 480, height }}>
          <BarChart data={rows} layout="vertical" margin={{ top: 0, right: 40, bottom: 0, left: 0 }} barCategoryGap={8}>
            <XAxis type="number" hide domain={[0, "dataMax"]} />
            <YAxis
              type="category"
              dataKey="label"
              width={124}
              tickLine={false}
              axisLine={{ stroke: "var(--chart-axis)" }}
              tick={axisTick}
              interval={0}
            />
            <Tooltip
              cursor={{ fill: "var(--muted)", opacity: 0.7 }}
              content={(props: TipProps) => <BarTooltip {...props} total={total} valueLabel={valueLabel} />}
            />
            <Bar dataKey="value" fill="var(--series-1)" radius={[0, 4, 4, 0]} maxBarSize={18} isAnimationActive={false}>
              <LabelList
                dataKey="value"
                position="right"
                offset={8}
                fill="var(--foreground)"
                fontSize={12}
                formatter={(value) => formatCount(Number(value))}
              />
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      }
      table={
        <DataTable
          caption={title}
          rows={rows}
          rowKey={(r) => r.label}
          columns={[
            { key: "label", label: "Name", render: (r) => r.label },
            { key: "value", label: valueLabel, align: "right", render: (r) => formatCount(r.value) },
            { key: "share", label: "Share", align: "right", render: (r) => formatPercent(total ? r.value / total : 0) },
          ]}
        />
      }
    />
  );
}

function BarTooltip({
  active,
  payload,
  total,
  valueLabel,
}: TipProps & { total: number; valueLabel: string }) {
  if (!active || !payload?.length) return null;
  const row = payload[0].payload as BarRow;
  return (
    <ChartTooltipCard
      title={row.label}
      rows={[
        { label: valueLabel, value: row.value, color: "var(--series-1)" },
        { label: "Share", value: formatPercent(total ? row.value / total : 0) },
      ]}
    />
  );
}
