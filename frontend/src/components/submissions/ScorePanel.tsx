import { Trophy, TriangleAlert } from "lucide-react";
import { useId } from "react";

import { Skeleton } from "@/components/ui/skeleton";
import { formatCount, formatDateTime, formatPercent } from "@/lib/format";
import { SUBMISSION_STATUS_STYLE } from "@/lib/status";
import type { ScoreSummary } from "@/types/api";

/** Confirmed points (officially Valid only) and the tie-break reference entry. */
export function ScorePanel({ score, timeZone }: { score: ScoreSummary | undefined; timeZone?: string }) {
  const id = useId();
  if (!score) return <Skeleton className="h-36 rounded-xl" />;
  const last = score.last_valid_submission;
  const stats: [string, string, string | null][] = [
    ["Pending", formatCount(score.pending), SUBMISSION_STATUS_STYLE.Pending.color],
    ["Rejected", formatCount(score.rejected), SUBMISSION_STATUS_STYLE.Rejected.color],
    ["External duplicate", formatCount(score.duplicate), SUBMISSION_STATUS_STYLE.Duplicate.color],
    ["Submissions recorded", formatCount(score.total_submissions), null],
    ["Success rate", formatPercent(score.validation_success_rate), null],
  ];

  return (
    <section aria-labelledby={id} className="grid gap-5 rounded-xl border bg-card p-5 shadow-xs lg:grid-cols-[auto_1fr_minmax(0,22rem)]">
      <div className="lg:pr-6">
        <h2 id={id} className="flex items-center gap-2 text-sm font-semibold">
          <Trophy className="size-4 text-muted-foreground" aria-hidden /> Score
        </h2>
        <p className="mt-2 text-5xl leading-none font-semibold tracking-tight">{formatCount(score.total_points)}</p>
        <p className="mt-1.5 text-xs text-muted-foreground">confirmed points · Valid only</p>
      </div>

      <dl className="grid grid-cols-2 content-start gap-x-6 gap-y-3 sm:grid-cols-3 lg:border-l lg:pl-6">
        {stats.map(([label, value, color]) => (
          <div key={label}>
            <dt className="flex items-center gap-1.5 text-xs text-muted-foreground">
              {color && <span aria-hidden className="size-2 rounded-[3px]" style={{ background: color }} />}
              {label}
            </dt>
            <dd className="mt-0.5 text-lg font-semibold">{value}</dd>
          </div>
        ))}
      </dl>

      <div className="rounded-lg border bg-muted/40 p-3.5 text-sm">
        <p className="text-xs font-medium">Final point · tie-break reference</p>
        {last ? (
          <>
            <p className="mt-1.5 truncate font-mono text-[13px]" title={last.normalized_url}>
              {last.normalized_url}
            </p>
            <p className="mt-0.5 text-xs text-muted-foreground">
              Submitted <span className="tabular font-medium text-foreground">{formatDateTime(last.submitted_at, timeZone)}</span>{" "}
              by {last.submitted_by} · <span className="whitespace-nowrap">{last.id}</span>
            </p>
          </>
        ) : (
          <p className="mt-1.5 text-xs text-muted-foreground">No Valid entry yet.</p>
        )}
        <p className="mt-2 text-[11px] leading-relaxed text-muted-foreground">
          Uses the submission time of the entry that produced the final point, not the review time.
        </p>
      </div>

      {score.duplicate_valid_records > 0 && (
        <p className="flex items-start gap-2 rounded-md border border-warning-border bg-warning-bg px-3 py-2 text-xs text-warning-text lg:col-span-3">
          <TriangleAlert className="mt-px size-3.5 shrink-0" aria-hidden />
          {score.duplicate_valid_records} Valid record(s) repeat an already-scored URL and are not counted twice.
        </p>
      )}
    </section>
  );
}
