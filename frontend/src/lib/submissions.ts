import type { OfficialStatus } from "@/types/api";

import { SUBMISSION_STATUS_STYLE } from "./status";

export const OFFICIAL_STATUSES: OfficialStatus[] = ["Pending", "Valid", "Rejected", "Duplicate"];

/** Select options; "Duplicate" is labelled as the external (official) duplicate. */
export const OFFICIAL_STATUS_OPTIONS = OFFICIAL_STATUSES.map((s) => ({ value: s, label: SUBMISSION_STATUS_STYLE[s].label }));

/** Candidates the team approved for submission but has not submitted yet. */
export function readyQueueParams(): URLSearchParams {
  return new URLSearchParams([
    ["internal_status", "Ready to Submit"],
    ["submission_status", "Not Submitted"],
    ["sort", "priority"],
    ["order", "desc"],
    ["page", "1"],
    ["page_size", "200"],
  ]);
}
