import { TriangleAlert } from "lucide-react";
import { useId } from "react";

import { outcomeSegments } from "@/lib/dashboard";
import { formatCount, formatPercent } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { OfficialCounts } from "@/types/api";

import { OutcomeBar } from "./OutcomeBar";

/** Decisions recorded from the official competition platform. */
export function OfficialResults({ official, className }: { official: OfficialCounts; className?: string }) {
  const id = useId();
  const segments = outcomeSegments(official);

  return (
    <section aria-labelledby={id} className={cn("rounded-xl border bg-card p-5 shadow-xs", className)}>
      <div>
        <h2 id={id} className="text-sm font-semibold">
          Official results
        </h2>
        <p className="mt-0.5 text-xs text-muted-foreground">
          Statuses recorded from the competition platform — separate from the team's internal review.
        </p>
      </div>

      <div className="mt-5">
        <OutcomeBar segments={segments} />
      </div>

      <ul className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
        {segments.map((s) => (
          <li key={s.key} className="min-w-0">
            <p className="flex items-center gap-1.5 text-xs text-muted-foreground">
              <span aria-hidden className="size-2.5 shrink-0 rounded-[3px]" style={{ background: s.color }} />
              <span className="truncate">{s.label}</span>
            </p>
            <p className="mt-1 text-xl font-semibold tracking-tight">{formatCount(s.value)}</p>
          </li>
        ))}
      </ul>

      <dl className="mt-5 grid grid-cols-2 gap-3 border-t pt-4 text-sm sm:grid-cols-3">
        <div>
          <dt className="text-xs text-muted-foreground">Submissions recorded</dt>
          <dd className="mt-0.5 font-medium">{formatCount(official.total_submissions)}</dd>
        </div>
        <div>
          <dt className="text-xs text-muted-foreground">Validation success rate</dt>
          <dd className="mt-0.5 font-medium">{formatPercent(official.validation_success_rate)}</dd>
        </div>
        <div className="col-span-2 sm:col-span-1">
          <dt className="text-xs text-muted-foreground">Rate basis</dt>
          <dd className="mt-0.5 text-xs text-muted-foreground">Valid ÷ decided (Pending excluded)</dd>
        </div>
      </dl>

      {official.duplicate_valid_records > 0 && (
        <p className="mt-4 flex items-start gap-2 rounded-md border border-warning-border bg-warning-bg px-3 py-2 text-xs text-warning-text">
          <TriangleAlert className="mt-px size-3.5 shrink-0" aria-hidden />
          {official.duplicate_valid_records} Valid record(s) repeat an already-counted URL and are not scored twice.
        </p>
      )}
    </section>
  );
}
