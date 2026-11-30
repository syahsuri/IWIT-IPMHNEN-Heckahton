import { useId } from "react";

import { Badge } from "@/components/ui/badge";
import { OUTCOMES, type OutcomeSegment } from "@/lib/dashboard";
import { formatCount } from "@/lib/format";
import type { MemberStats, PerformanceRow } from "@/types/api";

import { Legend } from "./ChartCard";
import { OutcomeBar } from "./OutcomeBar";

function segmentsFor(stats: MemberStats): OutcomeSegment[] {
  const total = stats.valid + stats.pending + stats.rejected + stats.duplicate;
  return OUTCOMES.map((o) => ({ ...o, value: stats[o.key], share: total ? stats[o.key] / total : 0 }));
}

export function TeamPerformance({ rows }: { rows: PerformanceRow[] }) {
  const id = useId();
  return (
    <section aria-labelledby={id} className="rounded-xl border bg-card p-5 shadow-xs">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 id={id} className="text-sm font-semibold">
            Team performance
          </h2>
          <p className="mt-0.5 text-xs text-muted-foreground">
            Candidates researched and official outcomes of each person's submissions
          </p>
        </div>
        <Legend items={OUTCOMES.map((o) => ({ label: o.label, color: o.color }))} />
      </div>

      {rows.length === 0 ? (
        <p className="py-10 text-center text-sm text-muted-foreground">
          No activity yet. Performance appears once team members record candidates or submissions.
        </p>
      ) : (
        <div className="mt-4 overflow-x-auto">
          <table aria-labelledby={id} className="w-full min-w-[720px] text-sm">
            <thead>
              <tr className="border-b text-xs text-muted-foreground">
                <th scope="col" className="py-2 pr-3 text-left font-medium">Member</th>
                <th scope="col" className="px-3 py-2 text-right font-medium">Candidates</th>
                <th scope="col" className="px-3 py-2 text-right font-medium">Submitted</th>
                <th scope="col" className="w-[22%] px-3 py-2 text-left font-medium">Outcomes</th>
                <th scope="col" className="px-3 py-2 text-right font-medium">Valid</th>
                <th scope="col" className="px-3 py-2 text-right font-medium">Pending</th>
                <th scope="col" className="px-3 py-2 text-right font-medium">Rejected</th>
                <th scope="col" className="px-3 py-2 text-right font-medium">Duplicate</th>
                <th scope="col" className="py-2 pl-3 text-right font-medium">Points</th>
              </tr>
            </thead>
            <tbody className="tabular">
              {rows.map((row) => (
                <tr key={row.member_id ?? `name:${row.name}`} className="border-b last:border-0">
                  <td className="py-2.5 pr-3">
                    <span className="font-medium">{row.name}</span>
                    {!row.is_member && (
                      <Badge variant="outline" className="ml-2 text-[10px] font-normal text-muted-foreground">
                        not on team
                      </Badge>
                    )}
                  </td>
                  <td className="px-3 py-2.5 text-right">{formatCount(row.stats.candidates)}</td>
                  <td className="px-3 py-2.5 text-right">{formatCount(row.stats.submissions)}</td>
                  <td className="px-3 py-2.5">
                    <OutcomeBar segments={segmentsFor(row.stats)} size="thin" />
                  </td>
                  <td className="px-3 py-2.5 text-right">{formatCount(row.stats.valid)}</td>
                  <td className="px-3 py-2.5 text-right">{formatCount(row.stats.pending)}</td>
                  <td className="px-3 py-2.5 text-right">{formatCount(row.stats.rejected)}</td>
                  <td className="px-3 py-2.5 text-right">{formatCount(row.stats.duplicate)}</td>
                  <td className="py-2.5 pl-3 text-right font-semibold">{formatCount(row.stats.points)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
