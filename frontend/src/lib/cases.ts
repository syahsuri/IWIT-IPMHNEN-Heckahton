import type { CaseStatus, CategoryClaim, CheckStatus } from "@/types/api";

export const CATEGORY_CLAIMS: { value: CategoryClaim; label: string }[] = [
  { value: "judol", label: "Judi online (judol)" },
  { value: "penipuan", label: "Penipuan" },
  { value: "ilegal_lain", label: "Ilegal lain" },
  { value: "tidak_yakin", label: "Tidak yakin" },
];

export const CASE_STATUS_LABEL: Record<CaseStatus, string> = {
  draft: "Draft",
  ready: "Ready",
  submitted: "Submitted",
  updated: "Updated",
};

/** Dot colour of each case status. */
export const CASE_STATUS_DOT: Record<CaseStatus, string> = {
  draft: "bg-muted-foreground",
  ready: "bg-outcome-pending",
  submitted: "bg-outcome-valid",
  updated: "bg-outcome-valid",
};

export const CHECK_CLASS: Record<CheckStatus, string> = {
  pass: "text-success-text",
  warn: "text-warning-text",
  fail: "text-destructive",
  na: "text-muted-foreground",
};

export const CHECK_LABEL: Record<CheckStatus, string> = { pass: "Pass", warn: "Warning", fail: "Fail", na: "N/A" };

export function categoryLabel(value: CategoryClaim): string {
  return CATEGORY_CLAIMS.find((c) => c.value === value)?.label ?? value;
}

/** Seconds as "4m 05s". */
export function formatCountdown(seconds: number): string {
  const s = Math.max(0, Math.round(seconds));
  const m = Math.floor(s / 60);
  return m > 0 ? `${m}m ${String(s % 60).padStart(2, "0")}s` : `${s}s`;
}

/** Bytes as "1.2 MB". */
export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}
