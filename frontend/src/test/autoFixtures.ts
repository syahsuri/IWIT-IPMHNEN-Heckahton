import type { AutoJob, AutoSeed, SourceStat } from "@/types/api";

export function autoJobFixture(overrides: Partial<AutoJob> = {}): AutoJob {
  return {
    id: "a1b2c3d4e5",
    kind: "crtsh",
    status: "done",
    params: { keywords: ["gacor"] },
    actor: "Ani",
    started_at: "2026-12-05T00:10:00+07:00",
    finished_at: "2026-12-05T00:12:00+07:00",
    message: "Done: found 12, added 9, checked 9, reachable 4, AI-assessed 0, likely illegal 0, errors 0.",
    progress: { found: 12, added: 9, skipped: 3, checked: 9, reachable: 4, assessed: 0, likely_illegal: 0, errors: 0, rejected: 5 },
    log: ["00:10:01 'gacor': 12 domain(s) in the logs, 9 new, 4 reachable"],
    rejected: [{ host: "gacor-dead.com", reason: "Down (connection refused)", source: "Auto crt.sh: gacor" }],
    warnings: [],
    created_ids: ["CAN-000010"],
    ...overrides,
  };
}

export function seedFixture(overrides: Partial<AutoSeed> = {}): AutoSeed {
  return {
    id: "CAN-000001",
    normalized_url: "slot-a.id",
    category: "Judi Online",
    site_status: "Live",
    internal_status: "Approved",
    submission_status: "Not Submitted",
    ai_verdict: null,
    ai_confidence: null,
    reason: "Team: Approved",
    ...overrides,
  };
}

export const sourceStatsFixture: SourceStat[] = [
  { source: "Auto: crt.sh batch", candidates: 9, reachable: 4, likely_illegal: 2, submitted: 1, valid: 1 },
  { source: "Other / manual", candidates: 3, reachable: 3, likely_illegal: 0, submitted: 2, valid: 2 },
];

export const autoRoutes = {
  "GET /api/auto/jobs": [autoJobFixture()],
  "GET /api/auto/seeds": [seedFixture(), seedFixture({ id: "CAN-000002", normalized_url: "slot-b.net", reason: "AI: likely illegal (85%)" })],
  "GET /api/auto/sources": sourceStatsFixture,
};
