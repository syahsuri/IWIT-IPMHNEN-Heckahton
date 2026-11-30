import type { CategoryCount, Dashboard, InternalStatus, OfficialCounts } from "@/types/api";

export type OutcomeKey = "valid" | "pending" | "rejected" | "duplicate";

/** Fixed order and colors - validated as an adjacent set in both themes. */
export const OUTCOMES: { key: OutcomeKey; label: string; color: string; description: string }[] = [
  { key: "valid", label: "Valid", color: "var(--outcome-valid)", description: "Accepted by organizers · +1 point" },
  { key: "pending", label: "Pending", color: "var(--outcome-pending)", description: "Awaiting official review" },
  { key: "rejected", label: "Rejected", color: "var(--outcome-rejected)", description: "Not accepted by organizers" },
  {
    key: "duplicate",
    label: "External duplicate",
    color: "var(--outcome-duplicate)",
    description: "Already claimed on the official platform",
  },
];

export interface OutcomeSegment {
  key: OutcomeKey;
  label: string;
  color: string;
  description: string;
  value: number;
  share: number;
}

export function outcomeSegments(official: OfficialCounts): OutcomeSegment[] {
  const total = official.valid + official.pending + official.rejected + official.duplicate;
  return OUTCOMES.map((outcome) => {
    const value = official[outcome.key];
    return { ...outcome, value, share: total ? value / total : 0 };
  });
}

export const PIPELINE_ORDER: InternalStatus[] = [
  "New",
  "Investigating",
  "Needs Evidence",
  "Approved",
  "Ready to Submit",
  "Discarded",
];

export function pipelineRows(byStatus: Record<string, number>): { status: InternalStatus; count: number }[] {
  return PIPELINE_ORDER.map((status) => ({ status, count: byStatus[status] ?? 0 }));
}

/** Largest categories first; the tail folds into "Other" (never more than limit + 1 bars). */
export function topCategories(rows: CategoryCount[], limit = 6): CategoryCount[] {
  const sorted = [...rows].sort((a, b) => b.count - a.count || a.category.localeCompare(b.category));
  if (sorted.length <= limit) return sorted;
  const rest = sorted.slice(limit).reduce((sum, row) => sum + row.count, 0);
  return [...sorted.slice(0, limit), { category: "Other", count: rest }];
}

export function isEmptyDashboard(dashboard: Dashboard): boolean {
  return dashboard.candidates.total === 0 && dashboard.official.total_submissions === 0;
}
