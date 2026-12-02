import { act, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";

import {
  candidateDetailFixture,
  candidateFixture,
  dashboardFixture,
  memberFixture,
  mockFetch,
  pageOf,
  scoreFixture,
  shellRoutes,
  sourceFixture,
  submissionFixture,
} from "@/test/fixtures";
import { autoRoutes } from "@/test/autoFixtures";
import { renderApp } from "@/test/render";

/** Run axe on the whole document. Color contrast needs real layout, so it is checked visually instead. */
async function violations() {
  const result = await axe.run(document.body, {
    rules: { "color-contrast": { enabled: false } },
  });
  return result.violations.map((v) => `${v.id}: ${v.help} (${v.nodes.length}) → ${v.nodes[0]?.html.slice(0, 140)}`);
}

const routes = {
  ...shellRoutes,
  "GET /api/dashboard": dashboardFixture(),
  "GET /api/candidates": pageOf([candidateFixture(), candidateFixture({ id: "CAN-000002", normalized_url: "b.id", domain: "b.id" })], 2),
  "GET /api/candidates/facets": { categories: ["Gambling"], researchers: ["Ani"], discovery_sources: [] },
  "GET /api/candidates/CAN-000001": candidateDetailFixture({ submissions: [submissionFixture()] }),
  "GET /api/activity": pageOf([]),
  "GET /api/submissions": pageOf([submissionFixture()]),
  "GET /api/submissions/score": scoreFixture(),
  "GET /api/research/sources": [sourceFixture()],
  "GET /api/reports": [{ key: "candidates", title: "Full candidate dataset", description: "All", group: "Candidates", formats: ["csv", "xlsx"] }],
  "GET /api/system/consistency": { checked_at: "2026-11-30T12:00:00+07:00", ok: true, counts: { error: 0, warning: 0, info: 0 }, tables: {}, issues: [] },
  "GET /api/system/backups": [],
  "GET /api/team": [memberFixture()],
  ...autoRoutes,
};

const pages: [string, string][] = [
  ["/", "Dashboard"],
  ["/candidates", "Candidates"],
  ["/candidates/CAN-000001", "tokobudi.id"],
  ["/candidates/import", "Import candidates"],
  ["/discovery", "Discovery"],
  ["/discovery?tab=auto", "Discovery"],
  ["/submissions", "Submissions"],
  ["/research", "Research"],
  ["/team", "Team"],
  ["/reports", "Reports"],
  ["/system", "System"],
];

describe("accessibility of dialogs (axe)", () => {
  it.each([
    ["/candidates", "Add candidate", "Add candidate"],
    ["/submissions", "Record submission", "Record submission"],
    ["/team", "Add member", "Add team member"],
    ["/research", "Add source", "Add source"],
  ])("%s → %s dialog has no detectable violations", async (path, button, dialogName) => {
    mockFetch({ ...routes, "POST /api/urls/check": { original: "", valid: false, normalized: null, domain: null, error_code: "empty", error_message: "URL is required.", is_internal_duplicate: false, candidate_matches: [], submission_matches: [], scope: "internal", note: "" } });
    renderApp(path);
    await screen.findByRole("heading", { level: 1 });
    await userEvent.click(await screen.findByRole("button", { name: button }));
    await screen.findByRole("dialog", { name: dialogName });
    await act(async () => {
      await new Promise((r) => setTimeout(r, 200));
    });
    expect(await violations()).toEqual([]);
  });
});

describe("accessibility (axe)", () => {
  it.each(pages)("%s has no detectable violations", async (path, heading) => {
    mockFetch(routes);
    renderApp(path);
    // lazily loaded pages can take a while when the whole suite runs in parallel
    await screen.findByRole("heading", { level: 1, name: heading }, { timeout: 8000 });
    // let queries settle so the audited DOM is the loaded page, not skeletons
    await act(async () => {
      await new Promise((r) => setTimeout(r, 300));
    });
    expect(await violations()).toEqual([]);
  });
});
