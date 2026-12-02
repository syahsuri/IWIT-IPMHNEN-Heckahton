import type {
  Candidate,
  CandidateDetail,
  Dashboard,
  Evidence,
  ImportPreview,
  Page,
  ResearchSource,
  ScoreSummary,
  Submission,
  TeamMember,
} from "@/types/api";

export function candidateFixture(overrides: Partial<Candidate> = {}): Candidate {
  return {
    id: "CAN-000001",
    original_url: "https://www.TokoBudi.id/?ref=ig",
    normalized_url: "tokobudi.id",
    domain: "tokobudi.id",
    category: "Gambling",
    discovery_source: "Search engine",
    discovery_date: "2026-11-20",
    researcher: "Ani",
    evidence_url: "",
    evidence_notes: "",
    evidence_quality: null,
    internal_status: "New",
    priority: "Medium",
    submission_status: "Not Submitted",
    submission_timestamp: null,
    official_rejection_reason: "",
    reviewer_notes: "",
    site_status: null,
    site_checked_at: null,
    site_title: "",
    site_final_url: "",
    ai_category: "",
    ai_verdict: null,
    ai_confidence: null,
    ai_summary: "",
    ai_assessed_at: null,
    created_at: "2026-11-20T09:00:00+07:00",
    updated_at: "2026-11-20T09:00:00+07:00",
    duplicate: { is_duplicate: false, group_size: 1, first_record_id: null, is_first: true },
    ...overrides,
  };
}

export function pageOf<T>(items: T[], total = items.length, page = 1, page_size = 25): Page<T> {
  return { items, total, page, page_size, pages: Math.ceil(total / page_size) };
}

export function evidenceFixture(overrides: Partial<Evidence> = {}): Evidence {
  return {
    id: "EVD-000001",
    candidate_id: "CAN-000001",
    source_url: "https://news.example.id/artikel",
    description: "News report names the site as an illegal betting operator",
    discovered_at: "2026-11-21T10:00:00+07:00",
    quality: "Strong",
    researcher: "Ani",
    investigation_notes: "",
    file_reference: "",
    created_at: "2026-11-21T10:00:00+07:00",
    ...overrides,
  };
}

export function submissionFixture(overrides: Partial<Submission> = {}): Submission {
  return {
    id: "SUB-000001",
    candidate_id: "CAN-000001",
    submitted_url: "tokobudi.id",
    normalized_url: "tokobudi.id",
    submitted_by: "Ani",
    submitted_at: "2026-11-22T10:15:42+07:00",
    official_status: "Pending",
    rejection_reason: "",
    official_notes: "",
    status_updated_at: null,
    created_at: "2026-11-22T10:16:00+07:00",
    updated_at: "2026-11-22T10:16:00+07:00",
    ...overrides,
  };
}

export function candidateDetailFixture(overrides: Partial<CandidateDetail> = {}): CandidateDetail {
  return {
    ...candidateFixture(),
    evidence: [evidenceFixture()],
    submissions: [],
    duplicate_records: [],
    ...overrides,
  };
}

const zeroStats = { candidates: 0, submissions: 0, valid: 0, pending: 0, rejected: 0, duplicate: 0, points: 0 };

export function memberFixture(overrides: Partial<TeamMember> = {}): TeamMember {
  return {
    id: "MEM-000001",
    name: "Ani",
    role: "Lead researcher",
    assigned_category: "Gambling",
    active: true,
    created_at: "2026-11-01T09:00:00+07:00",
    stats: { ...zeroStats },
    ...overrides,
  };
}

export function sourceFixture(overrides: Partial<ResearchSource> = {}): ResearchSource {
  return {
    id: "SRC-000001",
    name: "Komdigi advisories",
    url: "https://www.komdigi.go.id/",
    source_type: "Government Advisory",
    description: "Official blocking announcements",
    notes: "",
    active: true,
    created_at: "2026-11-01T09:00:00+07:00",
    ...overrides,
  };
}

export function scoreFixture(overrides: Partial<ScoreSummary> = {}): ScoreSummary {
  const entry = (id: string, url: string, at: string, status: Submission["official_status"], awarded: number, cumulative: number) => ({
    id,
    candidate_id: "",
    normalized_url: url,
    submitted_by: "Ani",
    submitted_at: at,
    official_status: status,
    status_updated_at: null,
    points_awarded: awarded,
    cumulative_points: cumulative,
  });
  return {
    total_points: 2,
    total_submissions: 4,
    valid: 2,
    pending: 1,
    rejected: 1,
    duplicate: 0,
    duplicate_valid_records: 0,
    validation_success_rate: 0.6667,
    counted_submission_ids: ["SUB-000001", "SUB-000003"],
    last_valid_submission: {
      id: "SUB-000003",
      candidate_id: "CAN-000003",
      normalized_url: "slot-gacor.id",
      submitted_by: "Budi",
      submitted_at: "2026-11-29T14:05:09+07:00",
    },
    chronology: [
      entry("SUB-000001", "tokobudi.id", "2026-11-28T09:00:00+07:00", "Valid", 1, 1),
      entry("SUB-000002", "lain.id", "2026-11-28T10:30:00+07:00", "Rejected", 0, 1),
      entry("SUB-000003", "slot-gacor.id", "2026-11-29T14:05:09+07:00", "Valid", 1, 2),
      entry("SUB-000004", "baru.id", "2026-11-30T08:00:00+07:00", "Pending", 0, 2),
    ],
    ...overrides,
  };
}

export function importPreviewFixture(overrides: Partial<ImportPreview> = {}): ImportPreview {
  const row = (r: Partial<ImportPreview["rows"][number]>): ImportPreview["rows"][number] => ({
    row: 2,
    status: "new",
    original_url: "",
    normalized_url: null,
    values: { category: "Gambling", researcher: "Ani", internal_status: "New", priority: "Medium", evidence_quality: null, discovery_date: null },
    errors: [],
    warnings: [],
    existing_id: null,
    first_row: null,
    ...r,
  });
  return {
    token: "0123456789abcdef0123456789abcdef",
    file_name: "batch.csv",
    sheet: null,
    total_rows: 5,
    counts: { new: 2, duplicate_existing: 1, duplicate_in_file: 1, invalid: 1 },
    columns: [
      { column: "Website", field: "original_url", note: "imported" },
      { column: "Category", field: "category", note: "imported" },
      { column: "Normalized URL", field: null, note: "ignored: derived — recalculated by IWIT" },
    ],
    rows: [
      row({ row: 2, original_url: "https://www.Baru-Judi.id/", normalized_url: "baru-judi.id" }),
      row({ row: 3, status: "duplicate_existing", original_url: "tokobudi.id", normalized_url: "tokobudi.id", existing_id: "CAN-000001" }),
      row({ row: 4, status: "duplicate_in_file", original_url: "baru-judi.id", normalized_url: "baru-judi.id", first_row: 2 }),
      row({ row: 5, status: "invalid", original_url: "https://localhost/x", errors: [{ field: "original_url", message: "localhost URLs are not allowed." }] }),
      row({ row: 6, original_url: "siap.id", normalized_url: "siap.id", warnings: ["Researcher 'Ghost' is not a registered team member."] }),
    ],
    ...overrides,
  };
}

/** Endpoints the app shell calls on every page. */
export const shellRoutes = {
  "GET /api/health": { status: "ok", version: "0.1.0", tables: {} },
  "GET /api/system/info": { version: "0.1.0", data_dir: "x", timezone: "Asia/Jakarta", backup_retention: 50, row_counts: {} },
  "GET /api/team": [memberFixture(), memberFixture({ id: "MEM-000002", name: "Budi", assigned_category: "Phishing" })],
  "GET /api/ai/status": { configured: false, model: "deepseek-chat", provider: "api.deepseek.com" },
};

export function dashboardFixture(overrides: Partial<Dashboard> = {}): Dashboard {
  return {
    generated_at: "2026-11-30T12:00:00+07:00",
    candidates: {
      total: 12,
      internally_approved: 5,
      ready_to_submit: 2,
      submitted: 4,
      internal_duplicate_records: 1,
      internal_duplicate_groups: 1,
      invalid_rows: 0,
    },
    official: {
      points: 3,
      total_submissions: 6,
      valid: 3,
      pending: 1,
      rejected: 1,
      duplicate: 1,
      duplicate_valid_records: 0,
      validation_success_rate: 0.6,
      last_valid_submission: {
        id: "SUB-000005",
        candidate_id: "CAN-000009",
        normalized_url: "contoh-judi.id/promo",
        submitted_by: "Ani",
        submitted_at: "2026-11-30T10:15:42+07:00",
      },
    },
    by_category: [
      { category: "Gambling", count: 7 },
      { category: "Phishing", count: 3 },
      { category: "Piracy", count: 2 },
    ],
    by_internal_status: {
      New: 3,
      Investigating: 2,
      "Needs Evidence": 1,
      Approved: 3,
      "Ready to Submit": 2,
      Discarded: 1,
    },
    by_priority: { Low: 2, Medium: 6, High: 4 },
    timeline: [
      { date: "2026-11-29", submitted: 2, valid: 1, pending: 0, rejected: 1, duplicate: 0, points: 1, cumulative_points: 1 },
      { date: "2026-11-30", submitted: 4, valid: 2, pending: 1, rejected: 0, duplicate: 1, points: 2, cumulative_points: 3 },
    ],
    team_performance: [
      {
        name: "Ani",
        is_member: true,
        member_id: "MEM-000001",
        stats: { candidates: 8, submissions: 4, valid: 2, pending: 1, rejected: 1, duplicate: 0, points: 2 },
      },
      {
        name: "Budi",
        is_member: true,
        member_id: "MEM-000002",
        stats: { candidates: 4, submissions: 2, valid: 1, pending: 0, rejected: 0, duplicate: 1, points: 1 },
      },
    ],
    ...overrides,
  };
}

export function emptyDashboard(): Dashboard {
  return dashboardFixture({
    candidates: {
      total: 0,
      internally_approved: 0,
      ready_to_submit: 0,
      submitted: 0,
      internal_duplicate_records: 0,
      internal_duplicate_groups: 0,
      invalid_rows: 0,
    },
    official: {
      points: 0,
      total_submissions: 0,
      valid: 0,
      pending: 0,
      rejected: 0,
      duplicate: 0,
      duplicate_valid_records: 0,
      validation_success_rate: null,
      last_valid_submission: null,
    },
    by_category: [],
    by_internal_status: { New: 0, Investigating: 0, "Needs Evidence": 0, Approved: 0, "Ready to Submit": 0, Discarded: 0 },
    by_priority: { Low: 0, Medium: 0, High: 0 },
    timeline: [],
    team_performance: [],
  });
}

const REPLY = Symbol("reply");

interface Reply {
  [REPLY]: true;
  status: number;
  body?: unknown;
}

/** A non-200 (or empty) response for mockFetch. */
export function reply(status: number, body?: unknown): Reply {
  return { [REPLY]: true, status, body };
}

function isReply(value: unknown): value is Reply {
  return typeof value === "object" && value !== null && REPLY in value;
}

export interface MockRequest {
  method: string;
  url: string;
  path: string;
  query: URLSearchParams;
  body: unknown;
  init?: RequestInit;
}

/** A route handler: receives the request, returns a JSON body or reply(). */
export type RouteHandler = (request: MockRequest) => unknown;

function parseBody(init?: RequestInit): unknown {
  if (typeof init?.body === "string") {
    try {
      return JSON.parse(init.body);
    } catch {
      return init.body;
    }
  }
  return init?.body;
}

/**
 * Route-aware fetch stub: maps "METHOD /api/path" (query ignored) to a JSON body,
 * a reply(), or a handler function.
 */
export function mockFetch(routes: Record<string, unknown>) {
  const calls: MockRequest[] = [];
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const method = (init?.method ?? "GET").toUpperCase();
    const [path, search = ""] = url.split("?");
    const request: MockRequest = { method, url, path, query: new URLSearchParams(search), body: parseBody(init), init };
    calls.push(request);
    const route = routes[`${method} ${path}`];
    const match = typeof route === "function" ? (route as RouteHandler)(request) : route;
    if (match === undefined) {
      return new Response(JSON.stringify({ detail: `No mock for ${method} ${path}`, code: "not_found" }), {
        status: 404,
        headers: { "Content-Type": "application/json" },
      });
    }
    if (isReply(match)) {
      const { status, body } = match;
      return new Response(body === undefined ? null : JSON.stringify(body), {
        status,
        headers: { "Content-Type": "application/json" },
      });
    }
    return new Response(JSON.stringify(match), { status: 200, headers: { "Content-Type": "application/json" } });
  });
  vi.stubGlobal("fetch", fetchMock);
  return { fetchMock, calls };
}
