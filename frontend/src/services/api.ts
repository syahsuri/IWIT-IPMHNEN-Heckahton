import type {
  ActivityLog,
  AddCandidatesInput,
  AddCandidatesResult,
  AIStatus,
  AssessResult,
  AutoJob,
  AutoSeed,
  CrtshJobInput,
  SnowballJobInput,
  SourceStat,
  DiscoveryResult,
  Intel,
  OfficialStatus,
  QueriesResult,
  SiteCheckResult,
  SubmissionBulkResult,
  TriageRequest,
  TriageResult,
  ApiErrorBody,
  BackupInfo,
  BulkUpdateResult,
  Candidate,
  CandidateBulkChanges,
  CandidateDetail,
  CandidateFacets,
  CandidateInput,
  ConsistencyReport,
  Dashboard,
  Evidence,
  EvidenceInput,
  HealthResponse,
  ImportPreview,
  ImportResult,
  Page,
  RepairAction,
  ReportInfo,
  ResearchSource,
  ResearchSourceInput,
  ScoreSummary,
  StatusDecision,
  Submission,
  SubmissionInput,
  SystemInfo,
  TeamMember,
  TeamMemberInput,
  UrlCheck,
  UrlDuplicateCheck,
} from "@/types/api";

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly code: string,
    readonly body: ApiErrorBody,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

let actor = "";

/** The team member attributed in the activity log (sent as X-Actor). */
export function setActor(name: string) {
  actor = name.trim();
}

export function getActor(): string {
  return actor;
}

export interface RequestOptions extends Omit<RequestInit, "body"> {
  json?: unknown;
  body?: BodyInit;
}

export async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { json, headers: extraHeaders, ...init } = options;
  const headers = new Headers(extraHeaders);
  headers.set("Accept", "application/json");
  if (actor) headers.set("X-Actor", actor);
  let body = init.body;
  if (json !== undefined) {
    headers.set("Content-Type", "application/json");
    body = JSON.stringify(json);
  }

  let response: Response;
  try {
    response = await fetch(`/api${path}`, { ...init, headers, body });
  } catch {
    throw new ApiError(
      "Cannot reach the IWIT backend. Is it running (uvicorn app.main:app --reload)?",
      0,
      "network_error",
      { detail: "network error", code: "network_error" },
    );
  }

  if (response.status === 204) return undefined as T;
  const payload = await response.json().catch(() => null);
  if (!response.ok) {
    const errorBody: ApiErrorBody =
      payload && typeof payload === "object" && "detail" in payload
        ? (payload as ApiErrorBody)
        : { detail: `Request failed (${response.status})`, code: "http_error" };
    throw new ApiError(String(errorBody.detail), response.status, errorBody.code ?? "http_error", errorBody);
  }
  return payload as T;
}

const enc = encodeURIComponent;
const dupFlag = (allowDuplicate?: boolean) => (allowDuplicate ? "?allow_duplicate=true" : "");
const qs = (params?: URLSearchParams) => (params && params.toString() ? `?${params}` : "");
const versionHeader = (expectedUpdatedAt?: string): HeadersInit | undefined =>
  expectedUpdatedAt ? { "X-Expected-Updated-At": expectedUpdatedAt } : undefined;

export const api = {
  health: () => request<HealthResponse>("/health"),
  dashboard: () => request<Dashboard>("/dashboard"),
  systemInfo: () => request<SystemInfo>("/system/info"),
  candidates: {
    list: (params: URLSearchParams) => request<Page<Candidate>>(`/candidates${qs(params)}`),
    get: (id: string) => request<CandidateDetail>(`/candidates/${enc(id)}`),
    create: (body: CandidateInput, allowDuplicate?: boolean) =>
      request<Candidate>(`/candidates${dupFlag(allowDuplicate)}`, { method: "POST", json: body }),
    /** ``expectedUpdatedAt``: the version the user edited; the server refuses (409) if it changed since. */
    update: (id: string, body: Partial<CandidateInput>, allowDuplicate?: boolean, expectedUpdatedAt?: string) =>
      request<Candidate>(`/candidates/${enc(id)}${dupFlag(allowDuplicate)}`, {
        method: "PATCH",
        json: body,
        headers: versionHeader(expectedUpdatedAt),
      }),
    remove: (id: string) => request<void>(`/candidates/${enc(id)}`, { method: "DELETE" }),
    bulk: (ids: string[], changes: CandidateBulkChanges) =>
      request<BulkUpdateResult>("/candidates/bulk", { method: "PATCH", json: { ids, changes } }),
    facets: () => request<CandidateFacets>("/candidates/facets"),
  },
  evidence: {
    list: (candidateId: string) => request<Evidence[]>(`/candidates/${enc(candidateId)}/evidence`),
    create: (candidateId: string, body: EvidenceInput) =>
      request<Evidence>(`/candidates/${enc(candidateId)}/evidence`, { method: "POST", json: body }),
    update: (id: string, body: Partial<EvidenceInput>) => request<Evidence>(`/evidence/${enc(id)}`, { method: "PATCH", json: body }),
    remove: (id: string) => request<void>(`/evidence/${enc(id)}`, { method: "DELETE" }),
    upload: (id: string, file: File) => {
      const form = new FormData();
      form.append("file", file);
      return request<Evidence>(`/evidence/${enc(id)}/file`, { method: "POST", body: form });
    },
    fileUrl: (id: string) => `/api/evidence/${enc(id)}/file`,
  },
  submissions: {
    list: (params: URLSearchParams) => request<Page<Submission>>(`/submissions${qs(params)}`),
    create: (body: SubmissionInput, allowDuplicate?: boolean) =>
      request<Submission>(`/submissions${dupFlag(allowDuplicate)}`, { method: "POST", json: body }),
    update: (id: string, body: Partial<SubmissionInput>, expectedUpdatedAt?: string) =>
      request<Submission>(`/submissions/${enc(id)}`, { method: "PATCH", json: body, headers: versionHeader(expectedUpdatedAt) }),
    setStatus: (id: string, body: StatusDecision) =>
      request<Submission>(`/submissions/${enc(id)}/status`, { method: "PATCH", json: body }),
    remove: (id: string) => request<void>(`/submissions/${enc(id)}`, { method: "DELETE" }),
    score: () => request<ScoreSummary>("/submissions/score"),
    bulkCreate: (body: { urls: string[]; submitted_by: string; submitted_at?: string | null; allow_duplicate?: boolean }) =>
      request<SubmissionBulkResult>("/submissions/bulk", { method: "POST", json: body }),
    bulkStatus: (body: { urls: string[]; official_status: OfficialStatus; rejection_reason?: string }) =>
      request<SubmissionBulkResult>("/submissions/bulk-status", { method: "POST", json: body }),
  },
  intel: {
    aiStatus: () => request<AIStatus>("/ai/status"),
    get: (candidateId: string) => request<Intel>(`/candidates/${enc(candidateId)}/intel`),
    siteCheck: (candidateId: string, saveEvidence = true) =>
      request<SiteCheckResult>(`/candidates/${enc(candidateId)}/site-check`, { method: "POST", json: { save_evidence: saveEvidence } }),
    assess: (candidateId: string) => request<AssessResult>(`/candidates/${enc(candidateId)}/ai-assess`, { method: "POST" }),
    triage: (body: TriageRequest) => request<TriageResult>("/triage", { method: "POST", json: body }),
  },
  discovery: {
    extract: (text: string, keepPath: boolean) =>
      request<DiscoveryResult>("/discovery/extract", { method: "POST", json: { text, keep_path: keepPath } }),
    classify: (urls: string[], keepPath = false) =>
      request<DiscoveryResult>("/discovery/classify", { method: "POST", json: { urls, keep_path: keepPath } }),
    ctSearch: (keyword: string, days: number) =>
      request<DiscoveryResult>("/discovery/ct-search", { method: "POST", json: { keyword, days } }),
    queries: (body: { category: string; keywords: string; count: number; use_ai: boolean }) =>
      request<QueriesResult>("/discovery/queries", { method: "POST", json: body }),
    addCandidates: (body: AddCandidatesInput) =>
      request<AddCandidatesResult>("/discovery/candidates", { method: "POST", json: body }),
  },
  auto: {
    jobs: () => request<AutoJob[]>("/auto/jobs"),
    job: (id: string) => request<AutoJob>(`/auto/jobs/${enc(id)}`),
    startCrtsh: (body: CrtshJobInput) => request<AutoJob>("/auto/crtsh", { method: "POST", json: body }),
    startSnowball: (body: SnowballJobInput) => request<AutoJob>("/auto/snowball", { method: "POST", json: body }),
    stop: (id: string) => request<AutoJob>(`/auto/jobs/${enc(id)}/stop`, { method: "POST" }),
    seeds: (limit = 30) => request<AutoSeed[]>(`/auto/seeds?limit=${limit}`),
    sources: () => request<SourceStat[]>("/auto/sources"),
  },
  team: {
    list: () => request<TeamMember[]>("/team"),
    create: (body: TeamMemberInput) => request<TeamMember>("/team", { method: "POST", json: body }),
    update: (id: string, body: Partial<TeamMemberInput>) => request<TeamMember>(`/team/${enc(id)}`, { method: "PATCH", json: body }),
    remove: (id: string) => request<void>(`/team/${enc(id)}`, { method: "DELETE" }),
  },
  sources: {
    list: (params?: URLSearchParams) => request<ResearchSource[]>(`/research/sources${qs(params)}`),
    create: (body: ResearchSourceInput) => request<ResearchSource>("/research/sources", { method: "POST", json: body }),
    update: (id: string, body: Partial<ResearchSourceInput>) =>
      request<ResearchSource>(`/research/sources/${enc(id)}`, { method: "PATCH", json: body }),
    remove: (id: string) => request<void>(`/research/sources/${enc(id)}`, { method: "DELETE" }),
  },
  activity: {
    list: (params: URLSearchParams) => request<Page<ActivityLog>>(`/activity${qs(params)}`),
  },
  system: {
    consistency: () => request<ConsistencyReport>("/system/consistency"),
    backups: (table?: string) => request<BackupInfo[]>(`/system/backups${table ? `?table=${enc(table)}` : ""}`),
    backupAll: (reason: string) => request<BackupInfo[]>("/system/backups", { method: "POST", json: { reason } }),
    restore: (backupId: string) => request<{ restored: string; table: string }>("/system/restore", { method: "POST", json: { backup_id: backupId } }),
    restoreSnapshot: (snapshot: string) =>
      request<{ snapshot: string; tables: string[] }>("/system/restore-snapshot", { method: "POST", json: { snapshot } }),
    repair: (actions: RepairAction[]) => request<{ changed: Record<string, number> }>("/system/repair", { method: "POST", json: { actions } }),
    /** Backup ids are "<table>/<file>"; each part is encoded separately. */
    backupUrl: (backupId: string) => `/api/system/backups/${backupId.split("/").map(enc).join("/")}`,
  },
  reports: {
    list: () => request<ReportInfo[]>("/reports"),
    /** Download URL (served as an attachment). Extra params apply candidate filters. */
    url: (key: string, format: "csv" | "xlsx", filters?: URLSearchParams) => {
      const params = new URLSearchParams({ format });
      filters?.forEach((value, name) => params.append(name, value));
      return `/api/reports/${enc(key)}?${params}`;
    },
    writeupUrl: (teamName: string) => `/api/writeup${teamName.trim() ? `?team_name=${enc(teamName.trim())}` : ""}`,
  },
  imports: {
    preview: (file: File) => {
      const form = new FormData();
      form.append("file", file);
      return request<ImportPreview>("/import/candidates/preview", { method: "POST", body: form });
    },
    commit: (token: string, includeDuplicates: boolean) =>
      request<ImportResult>("/import/candidates/commit", {
        method: "POST",
        json: { token, include_duplicates: includeDuplicates },
      }),
    templateUrl: (format: "csv" | "xlsx") => `/api/import/candidates/template?format=${format}`,
  },
  urls: {
    normalize: (url: string) => request<UrlCheck>("/urls/normalize", { method: "POST", json: { url } }),
    check: (url: string) => request<UrlDuplicateCheck>("/urls/check", { method: "POST", json: { url } }),
  },
};
