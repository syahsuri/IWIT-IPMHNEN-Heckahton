import { Trophy } from "lucide-react";
import { useId } from "react";

import { formatCount, formatDateTime } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { OfficialCounts } from "@/types/api";

/** The one hero figure: confirmed competition points (officially Valid only). */
export function HeroPoints({ official, timeZone, className }: { official: OfficialCounts; timeZone?: string; className?: string }) {
  const id = useId();
  const last = official.last_valid_submission;
  return (
    <section
      aria-labelledby={id}
      className={cn(
        "relative overflow-hidden rounded-xl border bg-card p-5 shadow-xs",
        "bg-gradient-to-br from-primary/[0.06] via-card to-card",
        className,
      )}
    >
      <div className="flex items-center justify-between">
        <h2 id={id} className="text-sm font-semibold">
          Confirmed points
        </h2>
        <Trophy className="size-4 text-muted-foreground" aria-hidden />
      </div>
      <p className="mt-3 text-6xl leading-none font-semibold tracking-tight">{formatCount(official.points)}</p>
      <p className="mt-2 text-xs text-muted-foreground">
        Only officially Valid entries count. Pending, Rejected and Duplicate score zero.
      </p>

      <div className="mt-5 border-t pt-4">
        <p className="text-xs text-muted-foreground">Final point · tie-break reference</p>
        {last ? (
          <>
            <p className="mt-1 truncate font-mono text-[13px]" title={last.normalized_url}>
              {last.normalized_url}
            </p>
            <p className="mt-0.5 text-xs text-muted-foreground">
              Submitted <span className="tabular text-foreground">{formatDateTime(last.submitted_at, timeZone)}</span> by{" "}
              {last.submitted_by}
            </p>
          </>
        ) : (
          <p className="mt-1 text-sm text-muted-foreground">No Valid entries yet.</p>
        )}
      </div>
    </section>
  );
}
