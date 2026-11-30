/** Types mirroring the FastAPI response schemas (backend/app/schemas). */

export type OfficialStatus = "Pending" | "Valid" | "Rejected" | "Duplicate";
export type SubmissionStatus = "Not Submitted" | OfficialStatus;
export type InternalStatus =
  | "New"
  | "Investigating"
  | "Needs Evidence"
  | "Approved"
  | "Ready to Submit"
  | "Discarded";
export type Priority = "Low" | "Medium" | "High";
export type EvidenceQuality = "Weak" | "Moderate" | "Strong";

export interface HealthResponse {
  status: string;
  version: string;
  tables: Record<string, boolean>;
}

export interface SystemInfo {
  version: string;
  data_dir: string;
  timezone: string;
  backup_retention: number;
  row_counts: Record<string, number>;
}

export interface MemberStats {
  candidates: number;
  submissions: number;
  valid: number;
  pending: number;
  rejected: number;
  duplicate: number;
  points: number;
}

export interface TeamMember {
  id: string;
  name: string;
  role: string;
  assigned_category: string;
  active: boolean;
  created_at: string;
  stats: MemberStats;
}

export interface PerformanceRow {
  name: string;
  is_member: boolean;
  member_id: string | null;
  stats: MemberStats;
}

export interface LastValidSubmission {
  id: string;
  candidate_id: string;
  normalized_url: string;
  submitted_by: string;
  submitted_at: string;
}

export interface CandidateCounts {
  total: number;
  internally_approved: number;
  ready_to_submit: number;
  submitted: number;
  internal_duplicate_records: number;
  internal_duplicate_groups: number;
  invalid_rows: number;
}

export interface OfficialCounts {
  points: number;
  total_submissions: number;
  valid: number;
  pending: number;
  rejected: number;
  duplicate: number;
  duplicate_valid_records: number;
  validation_success_rate: number | null;
  last_valid_submission: LastValidSubmission | null;
}

export interface CategoryCount {
  category: string;
  count: number;
}

export interface TimelinePoint {
  date: string;
  submitted: number;
  valid: number;
  pending: number;
  rejected: number;
  duplicate: number;
  points: number;
  cumulative_points: number;
}

export interface Dashboard {
  generated_at: string;
  candidates: CandidateCounts;
  official: OfficialCounts;
  by_category: CategoryCount[];
  by_internal_status: Record<string, number>;
  by_priority: Record<string, number>;
  timeline: TimelinePoint[];
  team_performance: PerformanceRow[];
}

export interface CandidateSummary {
  id: string;
  original_url: string;
  normalized_url: string;
  category: string;
  researcher: string;
  internal_status: InternalStatus;
  submission_status: SubmissionStatus;
  created_at: string;
}

export interface SubmissionSummary {
  id: string;
  candidate_id: string;
  submitted_url: string;
  normalized_url: string;
  submitted_by: string;
  submitted_at: string;
  official_status: OfficialStatus;
}

export interface UrlCheck {
  original: string;
  valid: boolean;
  normalized: string | null;
  domain: string | null;
  error_code: string | null;
  error_message: string | null;
}

export interface UrlDuplicateCheck extends UrlCheck {
  is_internal_duplicate: boolean;
  candidate_matches: CandidateSummary[];
  submission_matches: SubmissionSummary[];
  scope: "internal";
  note: string;
}

export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  pages: number;
}

export interface DuplicateInfo {
  is_duplicate: boolean;
  group_size: number;
  first_record_id: string | null;
  is_first: boolean;
}

export interface Candidate {
  id: string;
  original_url: string;
  normalized_url: string;
  domain: string;
  category: string;
  discovery_source: string;
  discovery_date: string | null;
  researcher: string;
  evidence_url: string;
  evidence_notes: string;
  evidence_quality: EvidenceQuality | null;
  internal_status: InternalStatus;
  priority: Priority;
  submission_status: SubmissionStatus;
  submission_timestamp: string | null;
  official_rejection_reason: string;
  reviewer_notes: string;
  created_at: string;
  updated_at: string;
  duplicate: DuplicateInfo;
}

/** Editable candidate fields (submission fields are derived server-side). */
export interface CandidateInput {
  original_url: string;
  category: string;
  discovery_source: string;
  discovery_date: string | null;
  researcher: string;
  evidence_url: string;
  evidence_notes: string;
  evidence_quality: EvidenceQuality | null;
  internal_status: InternalStatus;
  priority: Priority;
  reviewer_notes: string;
}

export type CandidateBulkChanges = Partial<Pick<CandidateInput, "category" | "researcher" | "priority" | "internal_status">>;

export interface Evidence {
  id: string;
  candidate_id: string;
  source_url: string;
  description: string;
  discovered_at: string;
  quality: EvidenceQuality;
  researcher: string;
  investigation_notes: string;
  file_reference: string;
  created_at: string;
}

export interface EvidenceInput {
  source_url: string;
  description: string;
  discovered_at?: string | null;
  quality: EvidenceQuality;
  researcher: string;
  investigation_notes: string;
  file_reference: string;
}

export interface Submission {
  id: string;
  candidate_id: string;
  submitted_url: string;
  normalized_url: string;
  submitted_by: string;
  submitted_at: string;
  official_status: OfficialStatus;
  rejection_reason: string;
  official_notes: string;
  status_updated_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface SubmissionInput {
  candidate_id: string;
  submitted_url: string;
  submitted_by: string;
  submitted_at: string | null;
  official_status: OfficialStatus;
  rejection_reason: string;
  official_notes: string;
}

export interface StatusDecision {
  official_status: OfficialStatus;
  rejection_reason?: string;
  official_notes?: string;
  status_updated_at?: string | null;
}

export interface ChronologyEntry {
  id: string;
  candidate_id: string;
  normalized_url: string;
  submitted_by: string;
  submitted_at: string;
  official_status: OfficialStatus;
  status_updated_at: string | null;
  points_awarded: number;
  cumulative_points: number;
}

export interface ScoreSummary {
  total_points: number;
  total_submissions: number;
  valid: number;
  pending: number;
  rejected: number;
  duplicate: number;
  duplicate_valid_records: number;
  validation_success_rate: number | null;
  counted_submission_ids: string[];
  last_valid_submission: LastValidSubmission | null;
  chronology: ChronologyEntry[];
}

export interface CandidateDetail extends Candidate {
  evidence: Evidence[];
  submissions: Submission[];
  duplicate_records: CandidateSummary[];
}

export interface CandidateFacets {
  categories: string[];
  researchers: string[];
  discovery_sources: string[];
}

export interface BulkUpdateResult {
  updated: number;
  items: Candidate[];
}

export type SourceType =
  | "Search Engine"
  | "Government Advisory"
  | "Official Report"
  | "News Publication"
  | "Security Research Directory"
  | "Other";

export interface ResearchSource {
  id: string;
  name: string;
  url: string;
  source_type: SourceType;
  description: string;
  notes: string;
  active: boolean;
  created_at: string;
}

export type ResearchSourceInput = Omit<ResearchSource, "id" | "created_at">;

export interface TeamMemberInput {
  name: string;
  role: string;
  assigned_category: string;
  active: boolean;
}

export interface ActivityLog {
  id: string;
  timestamp: string;
  actor: string;
  action: string;
  entity_type: string;
  entity_id: string;
  details: string;
}

export type ImportRowStatus = "new" | "duplicate_existing" | "duplicate_in_file" | "invalid";

export interface ImportPreview {
  token: string;
  file_name: string;
  sheet: string | null;
  total_rows: number;
  counts: Record<ImportRowStatus, number>;
  columns: { column: string; field: string | null; note: string }[];
  rows: {
    row: number;
    status: ImportRowStatus;
    original_url: string;
    normalized_url: string | null;
    values: Record<string, string | null>;
    errors: { field: string; message: string }[];
    warnings: string[];
    existing_id: string | null;
    first_row: number | null;
  }[];
}

export interface ImportResult {
  created: number;
  skipped_duplicates: number;
  skipped_invalid: number;
  created_ids: string[];
  file_name: string;
}

export interface ReportInfo {
  key: string;
  title: string;
  description: string;
  group: string;
  formats: ("csv" | "xlsx")[];
}

export interface BackupInfo {
  id: string;
  table: string;
  filename: string;
  created_at: string;
  reason: string;
  size: number;
  /** Timestamp shared by all tables backed up together ("back up all"). */
  snapshot: string;
}

export type IssueSeverity = "error" | "warning" | "info";

export interface ConsistencyIssue {
  severity: IssueSeverity;
  table: string;
  code: string;
  message: string;
  record_id: string | null;
  line: number | null;
}

export interface ConsistencyReport {
  checked_at: string;
  ok: boolean;
  counts: Record<IssueSeverity, number>;
  tables: Record<string, number>;
  issues: ConsistencyIssue[];
}

export type RepairAction = "normalized_urls" | "submission_status";

export interface ApiErrorBody {
  detail: string;
  code: string;
  errors?: { field: string; message: string }[];
  [key: string]: unknown;
}
