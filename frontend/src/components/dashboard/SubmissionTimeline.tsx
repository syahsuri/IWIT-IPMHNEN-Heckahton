import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { OUTCOMES, type OutcomeKey } from "@/lib/dashboard";
import { formatDay } from "@/lib/format";
import type { TimelinePoint } from "@/types/api";

import { ChartCard, Legend } from "./ChartCard";
import { ChartTooltipCard, axisTick, type TipProps } from "./ChartTooltip";
import { DataTable } from "./DataTable";

/** Submissions per day (by submission date), stacked by current official status. */
export function SubmissionTimeline({ timeline, className }: { timeline: TimelinePoint[]; className?: string }) {
  return (
    <ChartCard
      className={className}
      title="Submission timeline"
      description="Submissions per day by current official status"
      empty={timeline.length === 0 ? "No submissions recorded yet." : undefined}
      legend={<Legend items={OUTCOMES.map((o) => ({ label: o.label, color: o.color }))} />}
      chart={
        <ResponsiveContainer width="100%" height={240} initialDimension={{ width: 640, height: 240 }}>
          <BarChart data={timeline} margin={{ top: 4, right: 4, bottom: 0, left: -18 }} barCategoryGap="28%">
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
            <Tooltip cursor={{ fill: "var(--muted)", opacity: 0.7 }} content={TimelineTooltip} />
            {OUTCOMES.map((outcome) => (
              <Bar
                key={outcome.key}
                dataKey={outcome.key}
                name={outcome.label}
                stackId="outcomes"
                fill={outcome.color}
                maxBarSize={24}
                isAnimationActive={false}
                shape={(props: unknown) => <StackSegment {...(props as SegmentProps)} seriesKey={outcome.key} />}
              />
            ))}
          </BarChart>
        </ResponsiveContainer>
      }
      table={
        <DataTable
          caption="Submissions per day"
          rows={timeline}
          rowKey={(r) => r.date}
          columns={[
            { key: "date", label: "Date", render: (r) => formatDay(r.date) },
            { key: "submitted", label: "Submitted", align: "right", render: (r) => r.submitted },
            { key: "valid", label: "Valid", align: "right", render: (r) => r.valid },
            { key: "pending", label: "Pending", align: "right", render: (r) => r.pending },
            { key: "rejected", label: "Rejected", align: "right", render: (r) => r.rejected },
            { key: "duplicate", label: "Duplicate", align: "right", render: (r) => r.duplicate },
            { key: "points", label: "Points", align: "right", render: (r) => r.points },
          ]}
        />
      }
    />
  );
}

interface SegmentProps {
  x?: number;
  y?: number;
  width?: number;
  height?: number;
  fill?: string;
  payload?: TimelinePoint;
}

const RADIUS = 4;
const GAP = 2;

/**
 * One stacked segment. The topmost non-zero segment of each day gets the 4px
 * rounded data-end; a 2px surface gap separates segments (no outline stroke).
 */
function StackSegment({ x = 0, y = 0, width = 0, height = 0, fill, payload, seriesKey }: SegmentProps & { seriesKey: OutcomeKey }) {
  if (!payload || height <= 0 || width <= 0) return null;
  const topKey = [...OUTCOMES].reverse().find((o) => payload[o.key] > 0)?.key;
  const isTop = topKey === seriesKey;
  const isBottom = OUTCOMES.find((o) => payload[o.key] > 0)?.key === seriesKey;
  const top = isTop ? y : y + GAP / 2;
  const bottom = isBottom ? y + height : y + height - GAP / 2;
  const h = Math.max(bottom - top, 0);
  if (h === 0) return null;
  if (!isTop) return <rect x={x} y={top} width={width} height={h} fill={fill} />;
  const r = Math.min(RADIUS, width / 2, h);
  const path = `M${x},${top + h} V${top + r} Q${x},${top} ${x + r},${top} H${x + width - r} Q${x + width},${top} ${x + width},${top + r} V${top + h} Z`;
  return <path d={path} fill={fill} />;
}

function TimelineTooltip({ active, payload, label }: TipProps) {
  if (!active || !payload?.length) return null;
  const point = payload[0].payload as TimelinePoint;
  return (
    <ChartTooltipCard
      title={`${formatDay(String(label))} · ${point.submitted} submitted`}
      rows={OUTCOMES.map((o) => ({ label: o.label, value: point[o.key], color: o.color }))}
    />
  );
}
