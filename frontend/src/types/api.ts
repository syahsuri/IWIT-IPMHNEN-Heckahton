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
export type SiteStatus = "Live" | "Redirected" | "Protected" | "Blocked" | "Parked" | "Down" | "Error";
export type AIVerdict = "Likely illegal" | "Uncertain" | "Likely legal";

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
  /** eTLD+1 used as a submission's seed domain (subdomains count as one). */
  seed_domain?: string | null;
  error_code: string | null;
  error_message: string | null;
}

export interface RelatedMatch {
  relation: "path_variant" | "subdomain_variant";
  kind: "candidate" | "submission";
  id: string;
  normalized_url: string;
  status: string;
}

export interface UrlDuplicateCheck extends UrlCheck {
  is_internal_duplicate: boolean;
  candidate_matches: CandidateSummary[];
  submission_matches: SubmissionSummary[];
  related_matches?: RelatedMatch[];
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
  site_status: SiteStatus | null;
  site_checked_at: string | null;
  site_title: string;
  site_final_url: string;
  ai_category: string;
  ai_verdict: AIVerdict | null;
  ai_confidence: number | null;
  ai_summary: string;
  ai_assessed_at: string | null;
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

export type ImportRowStatus = "new" | "update" | "duplicate_existing" | "duplicate_in_file" | "invalid";

export interface ImportPreview {
  token: string;
  file_name: string;
  sheet: string | null;
  total_rows: number;
  counts: Record<Exclude<ImportRowStatus, "update">, number> & { update?: number };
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
    changes?: { field: string; old: string; new: string }[];
  }[];
}

export interface ImportResult {
  created: number;
  skipped_duplicates: number;
  skipped_invalid: number;
  created_ids: string[];
  file_name: string;
  updated?: number;
  unchanged?: number;
  updated_ids?: string[];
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

// ------------------------------------------------------------ site checks & AI

export interface AIStatus {
  configured: boolean;
  model: string;
  provider: string;
}

export interface SiteSnapshot {
  requested_url: string;
  status: SiteStatus;
  checked_at: string;
  final_url: string;
  http_status: number | null;
  title: string;
  description: string;
  text_excerpt: string;
  redirect_chain: string[];
  js_redirect: string;
  outbound_domains: string[];
  keyword_hits: Record<string, string[]>;
  likely_category: string;
  content_type: string;
  bytes_read: number;
  note: string;
  error: string;
  /** sha256 of the archived raw response (quote test source). */
  raw_sha256?: string;
}

export interface AIAssessment {
  category: string;
  verdict: AIVerdict;
  confidence: number;
  summary: string;
  indicators: string[];
  evidence_notes: string;
  model: string;
  assessed_at: string;
  used_site_snapshot: boolean;
}

export interface Intel {
  site: SiteSnapshot | null;
  ai: AIAssessment | null;
}

export interface SiteCheckResult {
  candidate: Candidate;
  site: SiteSnapshot;
  evidence_id: string | null;
}

export interface AssessResult {
  candidate: Candidate;
  ai: AIAssessment;
}

export interface TriageItem {
  id: string;
  normalized_url: string;
  site_status: SiteStatus | null;
  site_note: string;
  final_url: string;
  evidence_id: string | null;
  ai_category: string;
  ai_verdict: AIVerdict | null;
  ai_confidence: number | null;
  ai_summary: string;
  error: string;
}

export interface TriageResult {
  items: TriageItem[];
  checked: number;
  assessed: number;
  failed: number;
}

export interface TriageRequest {
  ids: string[];
  check_site: boolean;
  assess: boolean;
  save_evidence?: boolean;
}

// ------------------------------------------------------------------ discovery

export type DiscoveryStatus = "new" | "recorded" | "submitted" | "invalid" | "ignored" | "shortener";

export interface DiscoveryRow {
  original: string;
  status: DiscoveryStatus;
  normalized: string | null;
  domain: string | null;
  base_domain: string | null;
  reason: string;
  existing_id: string | null;
  related: RelatedMatch[];
  seen_at: string | null;
}

export interface DiscoveryResult {
  rows: DiscoveryRow[];
  counts: Partial<Record<DiscoveryStatus, number>>;
  found: number;
}

export interface SearchQuery {
  query: string;
  note: string;
}

export interface QueriesResult {
  source: "ai" | "templates";
  queries: SearchQuery[];
  notice: string;
}

export interface AddCandidatesInput {
  urls: string[];
  category: string;
  discovery_source: string;
  researcher: string;
  priority: Priority;
}

export interface AddCandidatesResult {
  created: CandidateSummary[];
  skipped: { url: string; reason: string; existing_id: string | null }[];
}

// ------------------------------------------------------------ bulk submissions

export interface BulkSkipped {
  url: string;
  normalized_url: string | null;
  code: string;
  reason: string;
  existing_id: string | null;
}

export interface SubmissionBulkResult {
  items: Submission[];
  skipped: BulkSkipped[];
}

// -------------------------------------------------------------- auto-discovery

export type AutoJobKind = "crtsh" | "snowball";
export type AutoJobStatus = "running" | "stopping" | "done" | "stopped" | "failed";

export interface AutoJobProgress {
  found: number;
  added: number;
  skipped: number;
  checked: number;
  reachable: number;
  assessed: number;
  likely_illegal: number;
  errors: number;
  /** Checked but not recorded by the quality gate, or filtered before the check. */
  rejected?: number;
}

export interface AutoRejectedHost {
  host: string;
  reason: string;
  source: string;
}

export interface AutoJob {
  id: string;
  kind: AutoJobKind;
  status: AutoJobStatus;
  params: Record<string, unknown>;
  actor: string;
  started_at: string;
  finished_at: string | null;
  message: string;
  progress: AutoJobProgress;
  log: string[];
  created_ids: string[];
  rejected?: AutoRejectedHost[];
  warnings?: string[];
}

export interface CrtshJobInput {
  keywords: string[];
  days: number;
  max_per_keyword: number;
  category: string;
  assess: boolean;
}

export interface SnowballJobInput {
  seed_ids: string[];
  depth: number;
  max_domains: number;
  max_seeds: number;
  assess: boolean;
}

export interface AutoSeed {
  id: string;
  normalized_url: string;
  category: string;
  site_status: SiteStatus | null;
  internal_status: InternalStatus;
  submission_status: SubmissionStatus;
  ai_verdict: AIVerdict | null;
  ai_confidence: number | null;
  reason: string;
}

export interface SourceStat {
  source: string;
  candidates: number;
  reachable: number;
  likely_illegal: number;
  submitted: number;
  valid: number;
}

// ---------------------------------------------------------------------------
// Cases ("Kasus"): one seed domain per official submission (handbook 2.1)
// ---------------------------------------------------------------------------

export type CaseStatus = "draft" | "ready" | "submitted" | "updated";
export type CategoryClaim = "judol" | "penipuan" | "ilegal_lain" | "tidak_yakin";
export type MemberRole = "seed" | "mirror" | "member";

export interface CaseMember {
  domain: string;
  candidate_id?: string | null;
  role: MemberRole;
  verified: boolean;
  note: string;
}

export interface CaseClaim {
  item_code: string;
  evidence_ref: string;
  quote: string;
  raw_sha256: string;
  ref_id: string;
  evidence_page?: number | null;
  note: string;
}

export interface CaseScreenshot {
  sha256: string;
  file: string;
  filename: string;
  content_type: string;
  size: number;
  domain: string;
  url_shown: string;
  taken_at: string | null;
  uploaded_at: string;
  uploaded_by: string;
  caption: string;
}

export interface Readiness {
  ready: boolean;
  missing: string[];
  warnings: string[];
}

export interface Case {
  id: string;
  seed_domain: string;
  category_claim: CategoryClaim;
  found_at: string | null;
  summary: string;
  members: CaseMember[];
  claims: CaseClaim[];
  screenshots: CaseScreenshot[];
  status: CaseStatus;
  notes: string;
  created_at: string;
  created_by: string;
  updated_at: string;
  updated_by: string;
  version: number;
  readiness: Readiness;
}

export interface CaseListItem {
  id: string;
  seed_domain: string;
  category_claim: CategoryClaim;
  status: CaseStatus;
  members: number;
  claims: string[];
  screenshots: number;
  found_at: string | null;
  updated_at: string;
  updated_by: string;
  readiness: Readiness;
}

export interface CaseCreateInput {
  seed: string;
  category_claim?: CategoryClaim | null;
  found_at?: string | null;
  summary?: string;
}

export interface CaseUpdateInput {
  version?: number;
  category_claim?: CategoryClaim;
  found_at?: string | null;
  summary?: string;
  members?: CaseMember[];
  claims?: CaseClaim[];
  status?: CaseStatus;
  notes?: string;
}

export interface ItemCode {
  code: string;
  points: number;
  cls: string;
  group: string;
  basis: string;
  allowed: boolean;
  milestone: boolean;
  needs_ref_id: boolean;
}

export interface TeamProfile {
  team: string;
  contact: string;
  extra_tools: string[];
}

export interface ScoreLine {
  code: string;
  points: number;
  cls: string;
  counted: number;
  reason: string;
}

export interface ScoreEstimate {
  lines: ScoreLine[];
  raw_total: number;
  before_cap: number;
  total: number;
  cap: number;
  notes: string[];
}

export interface CaseScore {
  case_id: string;
  claimed: ScoreEstimate;
  suggested: { codes: string[]; total: number; estimate: ScoreEstimate };
  evidence: Record<string, string>;
  unsupported_claims: string[];
  evidenced_unclaimed: { code: string; why: string }[];
  notes: string[];
  disclaimer: string;
}

export interface TeamScoreRow {
  case_id: string;
  seed_domain: string;
  status: CaseStatus;
  cluster_points: number;
  counted: number;
  note: string;
}

export interface TeamScore {
  total: number;
  clusters: TeamScoreRow[];
  rules: { full_value_clusters: number; later_multiplier: number; full_point_submissions: number };
  disclaimer: string;
}

export interface SharedSignal {
  class: string;
  value: string;
  domains: string[];
  weak: boolean;
}

export interface ClusterDomainInfo {
  candidate_id: string | null;
  signals_collected: boolean;
  classes: string[];
  strong_classes: string[];
  evidence: SharedSignal[];
  verified: boolean;
  connected: boolean;
}

export interface ClusterResult {
  case_id: string;
  seed_domain: string;
  domains: number;
  shared_signals: SharedSignal[];
  per_domain: Record<string, ClusterDomainInfo>;
  classes: string[];
  strong_classes: string[];
  supports: Record<string, boolean>;
  reasons: Record<string, string>;
  cluster_claim: string[];
  warnings: string[];
  suggestions: { domain: string; candidate_id: string; shared: string[] }[];
}

export interface ClaimsValidation {
  errors: string[];
  warnings: string[];
}

export interface DossierVersion {
  id: string;
  case_id: string;
  case_version: number;
  seed_domain: string;
  generated_at: string;
  generated_by: string;
  pdf_sha256: string;
  claims_sha256: string;
  size: number;
  pages: number;
  validation: ClaimsValidation;
  claims?: unknown;
}

export type CheckStatus = "pass" | "warn" | "fail" | "na";

export interface PresubmitItem {
  id: string;
  label: string;
  status: CheckStatus;
  detail: string;
}

export interface PresubmitResult {
  case_id: string;
  checked_at: string;
  planned_submit_at: string;
  ok: boolean;
  errors: number;
  warnings: number;
  items: PresubmitItem[];
  reminder: string;
}

export interface CaseHistoryItem {
  version: number | null;
  updated_at?: string | null;
  updated_by?: string | null;
  status?: string | null;
  claims: number;
}

export type SubmissionKind = "new" | "update" | "resubmit";

export interface SubmissionLogEntry {
  id: string;
  case_id: string;
  seed_domain: string;
  kind: SubmissionKind;
  submitted_at: string;
  recorded_at: string;
  recorded_by: string;
  platform_submission_id: string;
  dossier_version_id: string;
  pdf_sha256: string;
  claims_sha256: string;
  claims: string[];
  baseline: Record<string, unknown>;
  note: string;
  warnings: string[];
}

export interface SubmissionLogStatus {
  new_submissions: number;
  full_point_limit: number;
  full_point_remaining: number;
  last_new_at: string | null;
  next_new_allowed_at: string | null;
  cooldown_remaining_seconds: number;
  max_updates_per_submission: number;
}

export interface SubmissionLog {
  entries: SubmissionLogEntry[];
  status: SubmissionLogStatus;
}

export interface SubmissionLogInput {
  case_id: string;
  dossier_version_id: string;
  kind?: SubmissionKind | null;
  submitted_at?: string | null;
  platform_submission_id?: string;
  note?: string;
  safe_browsing?: string;
  google_site_count?: number | null;
  play_store_status?: string;
  override_cooldown?: boolean;
}

export interface CandidateSignals {
  candidate_id: string;
  seed_domain: string;
  collected_at: string;
  page: Record<string, unknown> | null;
  errors: Record<string, string>;
  item_hints: { code: string; why: string }[];
  [lookup: string]: unknown;
}

export interface QuoteCheck {
  ok: boolean;
  sha256: string;
  quote: string;
  offset: number | null;
  occurrences: number;
  context: string;
  message: string;
}

export interface RawSearchHit {
  offset: number;
  match: string;
  context: string;
}

// Abuse reports (T2.1): the app drafts and records; people send.
export type AbuseKind = "registrar" | "hosting" | "cdn" | "ads" | "store" | "komdigi" | "payment" | "other";
export type AbuseChannel = "email" | "form" | "portal" | "in_app" | "phone" | "other";
export type AbuseStatus = "draft" | "sent" | "acknowledged" | "actioned" | "rejected" | "no_reply";

export interface AbuseTarget {
  kind: AbuseKind;
  provider: string;
  channel: AbuseChannel;
  recipient: string;
  hint: string;
  domains: string[];
  why: string;
}

export interface AbuseDraft {
  kind: AbuseKind;
  provider: string;
  recipient: string;
  language: "id" | "en";
  subject: string;
  body: string;
  reminder: string;
}

export interface AbuseReply {
  id: string;
  received_at: string;
  summary: string;
  official: boolean;
  recorded_by: string;
  recorded_at: string;
}

export interface AbuseReport {
  id: string;
  case_id: string;
  seed_domain: string;
  kind: AbuseKind;
  provider: string;
  channel: AbuseChannel;
  recipient: string;
  subject: string;
  body: string;
  status: AbuseStatus;
  sent_at: string | null;
  sent_by: string;
  ticket_number: string;
  ticket_recorded_at: string | null;
  replies: AbuseReply[];
  screenshots: AbuseScreenshot[];
  note: string;
  created_at: string;
  created_by: string;
  updated_at: string;
  updated_by: string;
  warnings: string[];
}

/** Proof of a sent report, its ticket or a reply (URL bar or mail header and time visible). */
export interface AbuseScreenshot {
  sha256: string;
  file: string;
  filename: string;
  content_type: string;
  size: number;
  url_shown: string;
  taken_at: string;
  caption: string;
  uploaded_at: string;
  uploaded_by: string;
}

export interface AbuseReportInput {
  kind: AbuseKind;
  provider: string;
  channel?: AbuseChannel;
  recipient?: string;
  subject?: string;
  body?: string;
  sent_at?: string | null;
  note?: string;
}

export interface AbuseReportPatch {
  status?: AbuseStatus;
  channel?: AbuseChannel;
  recipient?: string;
  subject?: string;
  body?: string;
  sent_at?: string | null;
  ticket_number?: string;
  note?: string;
}

// Effect verification (T2.2): passive re-checks against the submission baseline.
export type EffectOutcome = "nxdomain" | "blocked" | "server_error" | "active" | "parked" | "unreachable" | "error";

export interface EffectCheck {
  id: string;
  case_id: string;
  seed_domain: string;
  checked_at: string;
  checked_by: string;
  outcome: EffectOutcome;
  site_status: SiteStatus;
  http_status: number | null;
  final_url: string;
  note: string;
  raw_sha256: string;
  dns: { status: "ok" | "no_a" | "NXDOMAIN" | "error"; a: string[]; error?: string };
  indonesian_network: boolean;
  remark: string;
}

export interface EffectBaseline {
  site_status: SiteStatus | null;
  http_status: number | null;
  checked_at: string | null;
  block_page: boolean;
  final_url: string | null;
}

export interface CaseEffects {
  case_id: string;
  seed_domain: string;
  submitted_at: string | null;
  baseline: EffectBaseline | null;
  first_action_at: string | null;
  checks: EffectCheck[];
  effects: Partial<Record<"ACT_NXDOMAIN" | "ACT_BLOCK", string>>;
  missing: string[];
  reminder: string;
}

export interface RecheckInput {
  indonesian_network: boolean;
  remark: string;
}
