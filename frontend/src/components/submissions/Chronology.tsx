import { SubmissionStatusBadge } from "@/components/StatusBadges";
import { Skeleton } from "@/components/ui/skeleton";
import { formatDateTime } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { ScoreSummary } from "@/types/api";

/** Every submission in submission-time order, with points awarded and the running total. */
export function Chronology({ score, timeZone }: { score: ScoreSummary | undefined; timeZone?: string }) {
  if (!score) return <Skeleton className="h-48 rounded-xl" />;
  const finalId = score.last_valid_submission?.id;
  const counted = new Set(score.counted_submission_ids);

  return (
    <div className="space-y-3">
      <p className="text-sm text-muted-foreground">
        Ordered by submission time. A Valid entry scores once per normalized URL; the last scoring entry is the tie-break
        reference.
      </p>
      <div className="overflow-x-auto rounded-xl border bg-card shadow-xs">
        <table aria-label="Scoring chronology" className="w-full min-w-[760px] text-sm">
          <thead>
            <tr className="border-b text-left text-xs text-muted-foreground">
              <th scope="col" className="h-10 px-3 font-medium">#</th>
              <th scope="col" className="px-3 font-medium">Submitted at</th>
              <th scope="col" className="px-3 font-medium">URL</th>
              <th scope="col" className="px-3 font-medium">By</th>
              <th scope="col" className="px-3 font-medium">Official status</th>
              <th scope="col" className="px-3 text-right font-medium">Points</th>
              <th scope="col" className="px-3 text-right font-medium">Total</th>
            </tr>
          </thead>
          <tbody className="tabular">
            {score.chronology.length === 0 && (
              <tr>
                <td colSpan={7} className="py-12 text-center text-sm text-muted-foreground">
                  No submissions recorded yet.
                </td>
              </tr>
            )}
            {score.chronology.map((entry, index) => {
              const isFinal = entry.id === finalId;
              const repeated = entry.official_status === "Valid" && !counted.has(entry.id);
              return (
                <tr key={entry.id} className={cn("border-b last:border-0", isFinal && "bg-outcome-valid/5")}>
                  <td className="px-3 py-2.5 text-muted-foreground">{index + 1}</td>
                  <td className="px-3 py-2.5 whitespace-nowrap">{formatDateTime(entry.submitted_at, timeZone)}</td>
                  <td className="max-w-72 px-3 py-2.5">
                    <span className="block truncate font-mono text-[13px]">{entry.normalized_url}</span>
                    <span className="text-xs text-muted-foreground">{entry.id}</span>
                  </td>
                  <td className="px-3 py-2.5">{entry.submitted_by}</td>
                  <td className="px-3 py-2.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <SubmissionStatusBadge status={entry.official_status} />
                      {isFinal && (
                        <span className="rounded border border-outcome-valid/40 px-1.5 py-px text-[11px] font-medium text-success-text">
                          Final point
                        </span>
                      )}
                      {repeated && <span className="text-[11px] text-warning-text">URL already scored</span>}
                    </div>
                  </td>
                  <td className="px-3 py-2.5 text-right">{entry.points_awarded ? "+1" : "0"}</td>
                  <td className="px-3 py-2.5 text-right font-semibold">{entry.cumulative_points}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
