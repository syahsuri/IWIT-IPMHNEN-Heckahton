import type { EvidenceQuality, InternalStatus, SubmissionStatus } from "@/types/api";

/** Internal review states - the team's own judgement, never an official verdict. */
export const INTERNAL_STATUS_STYLE: Record<InternalStatus, { dot: string; className: string }> = {
  New: { dot: "bg-muted-foreground/60", className: "" },
  Investigating: { dot: "bg-series-1", className: "" },
  "Needs Evidence": { dot: "bg-[#f2a600]", className: "" },
  Approved: { dot: "bg-outcome-valid", className: "" },
  "Ready to Submit": { dot: "bg-primary", className: "font-medium" },
  Discarded: { dot: "bg-muted-foreground/30", className: "text-muted-foreground" },
};

/** Official statuses (from the competition platform) share the dashboard's outcome colors. */
export const SUBMISSION_STATUS_STYLE: Record<SubmissionStatus, { label: string; color: string | null }> = {
  "Not Submitted": { label: "Not submitted", color: null },
  Pending: { label: "Pending", color: "var(--outcome-pending)" },
  Valid: { label: "Valid", color: "var(--outcome-valid)" },
  Rejected: { label: "Rejected", color: "var(--outcome-rejected)" },
  Duplicate: { label: "External duplicate", color: "var(--outcome-duplicate)" },
};

export const QUALITY_LEVEL: Record<EvidenceQuality, number> = { Weak: 1, Moderate: 2, Strong: 3 };
