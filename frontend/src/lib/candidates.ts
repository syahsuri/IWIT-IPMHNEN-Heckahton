import type { AIVerdict, EvidenceQuality, InternalStatus, Priority, SiteStatus, SubmissionStatus } from "@/types/api";

export const INTERNAL_STATUSES: InternalStatus[] = [
  "New",
  "Investigating",
  "Needs Evidence",
  "Approved",
  "Ready to Submit",
  "Discarded",
];
export const SUBMISSION_STATUSES: SubmissionStatus[] = ["Not Submitted", "Pending", "Valid", "Rejected", "Duplicate"];
export const PRIORITIES: Priority[] = ["High", "Medium", "Low"];
export const QUALITIES: EvidenceQuality[] = ["Strong", "Moderate", "Weak"];
export const SITE_STATUSES: SiteStatus[] = ["Live", "Redirected", "Protected", "Blocked", "Parked", "Down", "Error"];
export const AI_VERDICTS: AIVerdict[] = ["Likely illegal", "Uncertain", "Likely legal"];
export const PAGE_SIZES = [25, 50, 100, 200] as const;

/** Statuses that require documented evidence (enforced by the API). */
export const EVIDENCE_GATED: InternalStatus[] = ["Approved", "Ready to Submit"];

export const SORT_FIELDS = [
  "created_at",
  "updated_at",
  "discovery_date",
  "priority",
  "domain",
  "category",
  "researcher",
  "internal_status",
  "submission_status",
  "site_status",
  "ai_verdict",
  "ai_confidence",
  "ai_assessed_at",
  "id",
] as const;
export type SortField = (typeof SORT_FIELDS)[number];
export type SortOrder = "asc" | "desc";

export const LIST_FILTERS = [
  "category",
  "researcher",
  "internal_status",
  "submission_status",
  "priority",
  "evidence_quality",
  "site_status",
  "ai_verdict",
] as const;
export type ListFilter = (typeof LIST_FILTERS)[number];

export interface CandidateQuery {
  page: number;
  page_size: number;
  search: string;
  category: string[];
  researcher: string[];
  internal_status: string[];
  submission_status: string[];
  priority: string[];
  evidence_quality: string[];
  site_status: string[];
  ai_verdict: string[];
  duplicates_only: boolean;
  sort: SortField;
  order: SortOrder;
}

export const DEFAULT_QUERY: CandidateQuery = {
  page: 1,
  page_size: 25,
  search: "",
  category: [],
  researcher: [],
  internal_status: [],
  submission_status: [],
  priority: [],
  evidence_quality: [],
  site_status: [],
  ai_verdict: [],
  duplicates_only: false,
  sort: "created_at",
  order: "desc",
};

const ALLOWED_VALUES: Partial<Record<ListFilter, readonly string[]>> = {
  internal_status: INTERNAL_STATUSES,
  submission_status: SUBMISSION_STATUSES,
  priority: PRIORITIES,
  evidence_quality: QUALITIES,
  site_status: SITE_STATUSES,
  ai_verdict: AI_VERDICTS,
};

/** Read list state from the page URL, discarding anything invalid. */
export function parseQuery(params: URLSearchParams): CandidateQuery {
  const page = Number.parseInt(params.get("page") ?? "", 10);
  const pageSize = Number.parseInt(params.get("page_size") ?? "", 10);
  const sort = params.get("sort");
  const order = params.get("order");
  const query: CandidateQuery = {
    ...DEFAULT_QUERY,
    page: Number.isFinite(page) && page >= 1 ? page : 1,
    page_size: (PAGE_SIZES as readonly number[]).includes(pageSize) ? pageSize : DEFAULT_QUERY.page_size,
    search: (params.get("search") ?? "").trim(),
    duplicates_only: params.get("duplicates_only") === "true",
    sort: (SORT_FIELDS as readonly string[]).includes(sort ?? "") ? (sort as SortField) : DEFAULT_QUERY.sort,
    order: order === "asc" || order === "desc" ? order : DEFAULT_QUERY.order,
  };
  for (const key of LIST_FILTERS) {
    const allowed = ALLOWED_VALUES[key];
    const values = params.getAll(key).filter((v) => !allowed || allowed.includes(v));
    query[key] = [...new Set(values)];
  }
  return query;
}

function appendLists(params: URLSearchParams, query: CandidateQuery) {
  for (const key of LIST_FILTERS) {
    for (const value of query[key]) params.append(key, value);
  }
}

/** URL form: only non-default values, so links stay short and shareable. */
export function toSearchParams(query: CandidateQuery): URLSearchParams {
  const params = new URLSearchParams();
  if (query.search.trim()) params.set("search", query.search.trim());
  appendLists(params, query);
  if (query.duplicates_only) params.set("duplicates_only", "true");
  if (query.sort !== DEFAULT_QUERY.sort) params.set("sort", query.sort);
  if (query.order !== DEFAULT_QUERY.order) params.set("order", query.order);
  if (query.page !== 1) params.set("page", String(query.page));
  if (query.page_size !== DEFAULT_QUERY.page_size) params.set("page_size", String(query.page_size));
  return params;
}

/** API form: paging and sorting always explicit. */
export function toApiParams(query: CandidateQuery): URLSearchParams {
  const params = new URLSearchParams({
    page: String(query.page),
    page_size: String(query.page_size),
    sort: query.sort,
    order: query.order,
  });
  if (query.search.trim()) params.set("search", query.search.trim());
  appendLists(params, query);
  if (query.duplicates_only) params.set("duplicates_only", "true");
  return params;
}

/** Filters only (no paging/sorting) — used for exports of the current view. */
export function toFilterParams(query: CandidateQuery): URLSearchParams {
  const params = new URLSearchParams();
  if (query.search.trim()) params.set("search", query.search.trim());
  appendLists(params, query);
  if (query.duplicates_only) params.set("duplicates_only", "true");
  return params;
}

export function activeFilterCount(query: CandidateQuery): number {
  return (
    (query.search.trim() ? 1 : 0) +
    LIST_FILTERS.filter((key) => query[key].length > 0).length +
    (query.duplicates_only ? 1 : 0)
  );
}
