import {
  CartesianGrid,
  LabelList,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { formatDay } from "@/lib/format";
import type { TimelinePoint } from "@/types/api";

import { ChartCard } from "./ChartCard";
import { ChartTooltipCard, axisTick, type TipProps } from "./ChartTooltip";
import { DataTable } from "./DataTable";

/** Cumulative confirmed points by submission date (single series - no legend). */
export function PointsProgress({ timeline, className }: { timeline: TimelinePoint[]; className?: string }) {
  const lastIndex = timeline.length - 1;
  return (
    <ChartCard
      className={className}
      title="Confirmed points over time"
      description="Running total of Valid entries, by submission date"
      empty={timeline.length === 0 ? "Points appear once submissions are recorded." : undefined}
      chart={
        <ResponsiveContainer width="100%" height={240} initialDimension={{ width: 320, height: 240 }}>
          <LineChart data={timeline} margin={{ top: 20, right: 24, bottom: 0, left: -18 }}>
            <CartesianGrid vertical={false} stroke="var(--chart-grid)" />
            <XAxis
              dataKey="date"
              tickFormatter={formatDay}
              tickLine={false}
              axisLine={{ stroke: "var(--chart-axis)" }}
              tick={axisTick}
              minTickGap={12}
            />
            <YAxis allowDecimals={false} tickLine={false} axisLine={false} tick={axisTick} width={44} />
            <Tooltip cursor={{ stroke: "var(--chart-axis)", strokeWidth: 1 }} content={PointsTooltip} />
            <Line
              type="stepAfter"
              dataKey="cumulative_points"
              name="Points"
              stroke="var(--series-1)"
              strokeWidth={2}
              strokeLinejoin="round"
              strokeLinecap="round"
              dot={{ r: 4, fill: "var(--series-1)", stroke: "var(--card)", strokeWidth: 2 }}
              activeDot={{ r: 5, fill: "var(--series-1)", stroke: "var(--card)", strokeWidth: 2 }}
              isAnimationActive={false}
            >
              <LabelList
                dataKey="cumulative_points"
                position="top"
                offset={10}
                fill="var(--foreground)"
                fontSize={12}
                fontWeight={600}
                formatter={(value) => value}
                content={(props) => (props.index === lastIndex ? <EndLabel {...(props as EndLabelProps)} /> : null)}
              />
            </Line>
          </LineChart>
        </ResponsiveContainer>
      }
      table={
        <DataTable
          caption="Cumulative confirmed points"
          rows={timeline}
          rowKey={(r) => r.date}
          columns={[
            { key: "date", label: "Date", render: (r) => formatDay(r.date) },
            { key: "points", label: "New points", align: "right", render: (r) => r.points },
            { key: "cumulative", label: "Total", align: "right", render: (r) => r.cumulative_points },
          ]}
        />
      }
    />
  );
}

interface EndLabelProps {
  x?: number | string;
  y?: number | string;
  value?: number | string;
}

/** Only the endpoint is labeled. */
function EndLabel({ x, y, value }: EndLabelProps) {
  if (x === undefined || y === undefined) return null;
  return (
    <text x={Number(x)} y={Number(y) - 10} textAnchor="middle" fill="var(--foreground)" fontSize={12} fontWeight={600}>
      {value}
    </text>
  );
}

function PointsTooltip({ active, payload, label }: TipProps) {
  if (!active || !payload?.length) return null;
  const point = payload[0].payload as TimelinePoint;
  return (
    <ChartTooltipCard
      title={formatDay(String(label))}
      rows={[
        { label: "New points", value: point.points },
        { label: "Total points", value: point.cumulative_points, color: "var(--series-1)" },
      ]}
    />
  );
}
