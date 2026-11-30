import { ChartColumn, Table2 } from "lucide-react";
import { useId, useState, type ReactNode } from "react";

import { cn } from "@/lib/utils";

/**
 * Card for one chart. Every chart has a table-view twin (values are never
 * reachable through hover alone).
 */
export function ChartCard({
  title,
  description,
  legend,
  chart,
  table,
  empty,
  className,
}: {
  title: string;
  description?: ReactNode;
  legend?: ReactNode;
  chart: ReactNode;
  table: ReactNode;
  empty?: ReactNode;
  className?: string;
}) {
  const id = useId();
  const [view, setView] = useState<"chart" | "table">("chart");

  return (
    <section aria-labelledby={`${id}-title`} className={cn("rounded-xl border bg-card p-5 shadow-xs", className)}>
      <div className="flex items-start justify-between gap-4">
        <div className="min-w-0">
          <h2 id={`${id}-title`} className="text-sm font-semibold">
            {title}
          </h2>
          {description && <p className="mt-0.5 text-xs text-muted-foreground">{description}</p>}
        </div>
        {!empty && (
          <div className="flex shrink-0 rounded-md border p-0.5" role="group" aria-label="View">
            <ViewButton active={view === "chart"} onClick={() => setView("chart")} icon={<ChartColumn />} label="Chart" />
            <ViewButton active={view === "table"} onClick={() => setView("table")} icon={<Table2 />} label="Table" />
          </div>
        )}
      </div>
      {empty ? (
        <div className="grid min-h-40 place-items-center text-center text-sm text-muted-foreground">{empty}</div>
      ) : (
        <>
          {view === "chart" && legend && <div className="mt-3">{legend}</div>}
          <div className="mt-4">{view === "chart" ? chart : table}</div>
        </>
      )}
    </section>
  );
}

function ViewButton({ active, onClick, icon, label }: { active: boolean; onClick: () => void; icon: ReactNode; label: string }) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={active}
      className={cn(
        "flex items-center gap-1 rounded px-2 py-1 text-xs transition-colors [&_svg]:size-3.5",
        active ? "bg-accent font-medium text-foreground" : "text-muted-foreground hover:text-foreground",
      )}
    >
      {icon}
      {label}
    </button>
  );
}

export function Legend({ items }: { items: { label: string; color: string }[] }) {
  return (
    <ul className="flex flex-wrap gap-x-4 gap-y-1.5 text-xs text-muted-foreground">
      {items.map((item) => (
        <li key={item.label} className="flex items-center gap-1.5">
          <span aria-hidden className="size-2.5 rounded-[3px]" style={{ background: item.color }} />
          {item.label}
        </li>
      ))}
    </ul>
  );
}
