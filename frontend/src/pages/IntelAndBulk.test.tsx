import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import {
  candidateDetailFixture,
  candidateFixture,
  mockFetch,
  pageOf,
  reply,
  scoreFixture,
  shellRoutes,
  submissionFixture,
  type MockRequest,
} from "@/test/fixtures";
import { renderApp } from "@/test/render";
import type { Intel } from "@/types/api";

const last = (calls: MockRequest[], method: string, path: string) => calls.filter((c) => c.method === method && c.path === path).at(-1);

const intel: Intel = {
  site: {
    requested_url: "https://tokobudi.id",
    status: "Redirected",
    checked_at: "2026-12-05T01:00:00+07:00",
    final_url: "https://budi-gacor.com/",
    http_status: 200,
    title: "Budi Gacor Slot",
    description: "",
    text_excerpt: "Daftar slot gacor",
    redirect_chain: ["https://tokobudi.id", "https://budi-gacor.com/"],
    js_redirect: "",
    outbound_domains: ["mirror-budi.net"],
    keyword_hits: { "Judi Online": ["slot", "gacor"] },
    likely_category: "",
    content_type: "text/html",
    bytes_read: 1000,
    note: "moved to budi-gacor.com",
    error: "",
  },
  ai: {
    category: "Judi Online",
    verdict: "Likely illegal",
    confidence: 88,
    summary: "Situs slot online.",
    indicators: ["Promosi slot gacor"],
    evidence_notes: "Halaman depan mengalihkan ke situs slot.",
    model: "deepseek-chat",
    assessed_at: "2026-12-05T01:01:00+07:00",
    used_site_snapshot: true,
  },
};

async function pickActor(name = "Ani") {
  await userEvent.click(await screen.findByRole("combobox", { name: /acting as/i }));
  await userEvent.click(await screen.findByRole("option", { name }));
}

describe("candidate site check & AI card", () => {
  function setup(routes: Record<string, unknown> = {}) {
    const mock = mockFetch({
      ...shellRoutes,
      "GET /api/ai/status": { configured: true, model: "deepseek-chat", provider: "api.deepseek.com" },
      "GET /api/candidates/CAN-000001": candidateDetailFixture(),
      "GET /api/candidates/CAN-000001/intel": intel,
      "GET /api/activity": pageOf([]),
      ...routes,
    });
    renderApp("/candidates/CAN-000001");
    return mock;
  }

  it("shows the snapshot and the AI suggestion without making URLs clickable", async () => {
    setup();
    const card = (await screen.findByRole("heading", { name: "Site check & AI" })).closest("section")!;
    expect(await within(card).findByText("Budi Gacor Slot")).toBeInTheDocument();
    expect(within(card).getByText("Redirected")).toBeInTheDocument();
    expect(within(card).getByText("Likely illegal")).toBeInTheDocument();
    expect(within(card).getByText("88%")).toBeInTheDocument();
    expect(within(card).queryByRole("link", { name: /budi-gacor/ })).not.toBeInTheDocument();
  });

  it("re-checks the site", async () => {
    const { calls } = setup({
      "POST /api/candidates/CAN-000001/site-check": { candidate: candidateFixture({ site_status: "Live" }), site: { ...intel.site, status: "Live" }, evidence_id: "EVD-000009" },
    });
    await userEvent.click(await screen.findByRole("button", { name: "Re-check site" }));
    await waitFor(() => expect(last(calls, "POST", "/api/candidates/CAN-000001/site-check")?.body).toEqual({ save_evidence: true }));
  });

  it("applies the AI suggestion as category and evidence notes, with the loaded version", async () => {
    const { calls } = setup({ "PATCH /api/candidates/CAN-000001": candidateFixture({ category: "Judi Online" }) });
    await userEvent.click(await screen.findByRole("button", { name: /Use AI suggestion/ }));
    await waitFor(() => expect(last(calls, "PATCH", "/api/candidates/CAN-000001")).toBeDefined());
    const call = last(calls, "PATCH", "/api/candidates/CAN-000001")!;
    expect(call.body).toEqual({ category: "Judi Online", evidence_notes: "[AI deepseek-chat] Halaman depan mengalihkan ke situs slot." });
    expect(new Headers(call.init?.headers).get("X-Expected-Updated-At")).toBe("2026-11-20T09:00:00+07:00");
  });

  it("adds the redirect target and linked domains that are new", async () => {
    const { calls } = setup({
      "POST /api/discovery/classify": {
        found: 2, counts: { new: 1, recorded: 1 },
        rows: [
          { original: "budi-gacor.com", status: "new", normalized: "budi-gacor.com", domain: "budi-gacor.com", base_domain: "budi-gacor.com", reason: "", existing_id: null, related: [], seen_at: null },
          { original: "mirror-budi.net", status: "recorded", normalized: "mirror-budi.net", domain: "mirror-budi.net", base_domain: "mirror-budi.net", reason: "", existing_id: "CAN-000004", related: [], seen_at: null },
        ],
      },
      "POST /api/discovery/candidates": { created: [{ id: "CAN-000012" }], skipped: [] },
    });
    await userEvent.click(await screen.findByRole("button", { name: /Add new ones as candidates/ }));
    await waitFor(() => expect(last(calls, "POST", "/api/discovery/candidates")).toBeDefined());
    expect(last(calls, "POST", "/api/discovery/classify")?.body).toEqual({ urls: ["budi-gacor.com", "mirror-budi.net"], keep_path: false });
    expect(last(calls, "POST", "/api/discovery/candidates")?.body).toMatchObject({
      urls: ["budi-gacor.com"],
      discovery_source: "Linked from tokobudi.id",
    });
    expect(await screen.findByText("Added 1 new candidate(s).")).toBeInTheDocument();
  });
});

describe("fast submission recording", () => {
  const ready = candidateFixture({ id: "CAN-000007", normalized_url: "siap.id", internal_status: "Ready to Submit", priority: "High" });

  function setup(routes: Record<string, unknown> = {}) {
    const mock = mockFetch({
      ...shellRoutes,
      "GET /api/submissions": pageOf([]),
      "GET /api/submissions/score": scoreFixture(),
      "GET /api/candidates": pageOf([ready]),
      ...routes,
    });
    renderApp("/submissions?tab=queue");
    return mock;
  }

  it("copies and records a queued URL in one click, with undo", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
    const { calls } = setup({
      "POST /api/submissions": reply(201, submissionFixture({ id: "SUB-000020", normalized_url: "siap.id", submitted_at: "2026-12-05T00:00:05+07:00" })),
      "DELETE /api/submissions/SUB-000020": reply(204),
    });
    const quick = await screen.findByRole("button", { name: "Copy and mark siap.id as submitted now" });
    expect(quick).toBeDisabled(); // nobody picked under "Who is working?"
    await pickActor("Ani");
    await waitFor(() => expect(quick).toBeEnabled());
    await userEvent.click(quick);
    await waitFor(() =>
      expect(last(calls, "POST", "/api/submissions")?.body).toMatchObject({
        candidate_id: "CAN-000007",
        submitted_url: "siap.id",
        submitted_by: "Ani",
        submitted_at: null,
      }),
    );
    expect(writeText).toHaveBeenCalledWith("siap.id");
    expect(await screen.findByText(/SUB-000020/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Undo" }));
    await waitFor(() => expect(last(calls, "DELETE", "/api/submissions/SUB-000020")).toBeDefined());
  });

  it("records several submissions at once from the queue", async () => {
    const { calls } = setup({
      "POST /api/submissions/bulk": reply(201, {
        items: [submissionFixture({ id: "SUB-000021", normalized_url: "siap.id" })],
        skipped: [{ url: "lama.id", normalized_url: "lama.id", code: "already_submitted", reason: "Already submitted by the team (Pending)", existing_id: "SUB-000001" }],
      }),
    });
    await userEvent.click(await screen.findByRole("button", { name: /Record all/ }));
    const dialog = await screen.findByRole("dialog", { name: "Record several submissions" });
    const urls = within(dialog).getByLabelText("Submitted URLs");
    expect(urls).toHaveValue("siap.id");
    await userEvent.type(urls, "{Enter}lama.id");
    await userEvent.click(within(dialog).getByRole("combobox", { name: "Submitted by" }));
    await userEvent.click(await screen.findByRole("option", { name: "Budi" }));
    await userEvent.click(within(dialog).getByRole("button", { name: "Record 2 submissions" }));
    await waitFor(() =>
      expect(last(calls, "POST", "/api/submissions/bulk")?.body).toEqual({
        urls: ["siap.id", "lama.id"],
        submitted_by: "Budi",
        submitted_at: null,
        allow_duplicate: false,
      }),
    );
    expect(await within(dialog).findByText(/Recorded 1/)).toBeInTheDocument();
    expect(within(dialog).getByText(/Already submitted by the team/)).toBeInTheDocument();
  });

  it("updates many official statuses at once", async () => {
    const { calls } = setup({ "POST /api/submissions/bulk-status": { items: [submissionFixture({ official_status: "Rejected" })], skipped: [] } });
    await userEvent.click(await screen.findByRole("button", { name: /Update statuses/ }));
    const dialog = await screen.findByRole("dialog", { name: "Update official statuses" });
    await userEvent.type(within(dialog).getByLabelText("URLs"), "tokobudi.id");
    await userEvent.click(within(dialog).getByRole("combobox", { name: "Official status" }));
    await userEvent.click(await screen.findByRole("option", { name: "Rejected" }));
    await userEvent.type(within(dialog).getByLabelText("Rejection reason"), "Bukan situs ilegal");
    await userEvent.click(within(dialog).getByRole("button", { name: "Update 1 URL" }));
    await waitFor(() =>
      expect(last(calls, "POST", "/api/submissions/bulk-status")?.body).toEqual({
        urls: ["tokobudi.id"],
        official_status: "Rejected",
        rejection_reason: "Bukan situs ilegal",
      }),
    );
  });
});
