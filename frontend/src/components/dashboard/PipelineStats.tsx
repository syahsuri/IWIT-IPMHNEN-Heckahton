import { useId } from "react";

import type { CandidateCounts } from "@/types/api";

import { StatTile } from "./StatTile";

const candidatesLink = (params: [string, string][]) => `/candidates?${new URLSearchParams(params)}`;

/** The team's own research funnel - internal assessments, not official verdicts. */
export function PipelineStats({ counts }: { counts: CandidateCounts }) {
  const id = useId();
  const pendingApproval = counts.internally_approved - counts.ready_to_submit;
  return (
    <section aria-labelledby={id}>
      <div className="mb-3 flex items-baseline justify-between gap-4">
        <h2 id={id} className="text-sm font-semibold">
          Research pipeline <span className="font-normal text-muted-foreground">· internal</span>
        </h2>
      </div>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-5">
        <StatTile label="Candidates" value={counts.total} hint="Discovered websites" to="/candidates" />
        <StatTile
          label="Internally approved"
          value={counts.internally_approved}
          hint={`Approved or ready (${Math.max(pendingApproval, 0)} not yet queued)`}
          to={candidatesLink([
            ["internal_status", "Approved"],
            ["internal_status", "Ready to Submit"],
          ])}
        />
        <StatTile
          label="Ready to submit"
          value={counts.ready_to_submit}
          hint="Queued, not yet submitted"
          to={candidatesLink([
            ["internal_status", "Ready to Submit"],
            ["submission_status", "Not Submitted"],
          ])}
        />
        <StatTile label="Submitted" value={counts.submitted} hint="Candidates with a submission" to="/submissions" />
        <StatTile
          label="Internal duplicates"
          value={counts.internal_duplicate_records}
          hint={`${counts.internal_duplicate_groups} URL group(s) recorded more than once`}
          emphasis={counts.internal_duplicate_records > 0 ? "warning" : undefined}
          to={candidatesLink([["duplicates_only", "true"]])}
        />
      </div>
    </section>
  );
}
