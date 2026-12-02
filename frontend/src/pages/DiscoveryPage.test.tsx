import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { mockFetch, shellRoutes, type MockRequest } from "@/test/fixtures";
import { renderApp } from "@/test/render";
import type { DiscoveryResult } from "@/types/api";

const extracted: DiscoveryResult = {
  found: 4,
  counts: { new: 2, recorded: 1, ignored: 1 },
  rows: [
    { original: "gacor77[.]net", status: "new", normalized: "gacor77.net", domain: "gacor77.net", base_domain: "gacor77.net", reason: "", existing_id: null, related: [], seen_at: null },
    {
      original: "m.lama-slot.id", status: "new", normalized: "m.lama-slot.id", domain: "m.lama-slot.id", base_domain: "lama-slot.id", reason: "", existing_id: null,
      related: [{ relation: "subdomain_variant", kind: "submission", id: "SUB-000003", normalized_url: "lama-slot.id", status: "Valid" }], seen_at: null,
    },
    { original: "known.id", status: "recorded", normalized: "known.id", domain: "known.id", base_domain: "known.id", reason: "Already recorded internally (New)", existing_id: "CAN-000001", related: [], seen_at: null },
    { original: "facebook.com/x", status: "ignored", normalized: "facebook.com", domain: "facebook.com", base_domain: "facebook.com", reason: "Common legitimate platform", existing_id: null, related: [], seen_at: null },
  ],
};

const last = (calls: MockRequest[], method: string, path: string) => calls.filter((c) => c.method === method && c.path === path).at(-1);

function setup(routes: Record<string, unknown> = {}, route = "/discovery") {
  const mock = mockFetch({
    ...shellRoutes,
    "GET /api/candidates/facets": { categories: ["Gambling"], researchers: [], discovery_sources: [] },
    "POST /api/discovery/extract": extracted,
    ...routes,
  });
  renderApp(route);
  return mock;
}

describe("DiscoveryPage", () => {
  it("extracts URLs from pasted text and pre-selects only new, unrelated ones", async () => {
    const { calls } = setup();
    await userEvent.click(await screen.findByLabelText("Text to scan"));
    await userEvent.paste("promo gacor77[.]net");
    await userEvent.click(screen.getByRole("button", { name: "Extract URLs" }));
    const table = await screen.findByRole("table", { name: "Discovered URLs" });
    expect(last(calls, "POST", "/api/discovery/extract")?.body).toEqual({ text: "promo gacor77[.]net", keep_path: false });
    expect(within(table).getByRole("checkbox", { name: "Select gacor77.net" })).toBeChecked();
    // A subdomain of something already submitted is flagged and left for a human to decide.
    expect(within(table).getByRole("checkbox", { name: "Select m.lama-slot.id" })).not.toBeChecked();
    expect(within(table).getByText(/Other subdomain of/)).toHaveTextContent("lama-slot.id");
    expect(within(table).queryByRole("checkbox", { name: "Select known.id" })).not.toBeInTheDocument();
    expect(within(table).getByRole("link", { name: "CAN-000001" })).toBeInTheDocument();
  });

  it("adds the selected URLs as candidates and offers triage for them", async () => {
    const { calls } = setup({
      "POST /api/discovery/candidates": {
        created: [{ id: "CAN-000010", original_url: "gacor77.net", normalized_url: "gacor77.net", category: "Judi Online", researcher: "", internal_status: "New", submission_status: "Not Submitted", created_at: "2026-12-05T00:01:00+07:00" }],
        skipped: [],
      },
    });
    await userEvent.type(await screen.findByLabelText("Text to scan"), "x");
    await userEvent.click(screen.getByRole("button", { name: "Extract URLs" }));
    await screen.findByRole("table", { name: "Discovered URLs" });
    const category = screen.getByLabelText("Category");
    await userEvent.clear(category);
    await userEvent.type(category, "Judi Online");
    await userEvent.click(screen.getByRole("button", { name: "Add 1 as candidates" }));
    await waitFor(() =>
      expect(last(calls, "POST", "/api/discovery/candidates")?.body).toMatchObject({
        urls: ["gacor77.net"],
        category: "Judi Online",
        discovery_source: "Pasted text",
        priority: "Medium",
      }),
    );
    expect(await screen.findByText(/Added 1 candidate/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Check sites/ })).toBeEnabled();
    // AI is not configured in the shell routes, so AI actions stay disabled.
    expect(screen.getByRole("button", { name: /AI assess/ })).toBeDisabled();
  });

  it("runs a site check on the new candidates", async () => {
    const { calls } = setup({
      "POST /api/discovery/candidates": {
        created: [{ id: "CAN-000010", original_url: "gacor77.net", normalized_url: "gacor77.net", category: "Judi Online", researcher: "", internal_status: "New", submission_status: "Not Submitted", created_at: "2026-12-05T00:01:00+07:00" }],
        skipped: [],
      },
      "POST /api/triage": {
        items: [{ id: "CAN-000010", normalized_url: "gacor77.net", site_status: "Live", site_note: "", final_url: "https://gacor77.net", evidence_id: "EVD-000001", ai_category: "", ai_verdict: null, ai_confidence: null, ai_summary: "", error: "" }],
        checked: 1, assessed: 0, failed: 0,
      },
    });
    await userEvent.type(await screen.findByLabelText("Text to scan"), "x");
    await userEvent.click(screen.getByRole("button", { name: "Extract URLs" }));
    await userEvent.click(await screen.findByRole("button", { name: "Add 1 as candidates" }));
    await userEvent.click(await screen.findByRole("button", { name: /Check sites/ }));
    await waitFor(() => expect(last(calls, "POST", "/api/triage")?.body).toEqual({ ids: ["CAN-000010"], check_site: true, assess: false }));
    expect(await screen.findByText(/1\/1 reachable/)).toBeInTheDocument();
  });

  it("searches certificate logs for a keyword", async () => {
    const { calls } = setup({
      "POST /api/discovery/ct-search": {
        found: 1, counts: { new: 1 },
        rows: [{ original: "gacor99.com", status: "new", normalized: "gacor99.com", domain: "gacor99.com", base_domain: "gacor99.com", reason: "", existing_id: null, related: [], seen_at: "2026-12-04" }],
      },
    }, "/discovery?tab=certificates");
    await userEvent.type(await screen.findByLabelText("Keyword"), "gacor");
    await userEvent.click(screen.getByRole("button", { name: "Search logs" }));
    expect(await screen.findByText("Certificate from 2026-12-04")).toBeInTheDocument();
    expect(last(calls, "POST", "/api/discovery/ct-search")?.body).toEqual({ keyword: "gacor", days: 30 });
    expect(screen.getByLabelText("Discovery source")).toHaveValue("Certificate Transparency (crt.sh): gacor");
  });

  it("shows search query templates with search-engine links", async () => {
    setup({
      "POST /api/discovery/queries": { source: "templates", notice: "AI is not configured; showing built-in query templates.", queries: [{ query: '"slot gacor" daftar', note: "promo" }] },
    }, "/discovery?tab=queries");
    expect(await screen.findByRole("button", { name: "Generate with AI" })).toBeDisabled();
    await userEvent.click(screen.getByRole("button", { name: "Templates" }));
    const link = await screen.findByRole("link", { name: 'Search Google for "slot gacor" daftar' });
    expect(link).toHaveAttribute("href", "https://www.google.com/search?q=%22slot%20gacor%22%20daftar");
    expect(link).toHaveAttribute("target", "_blank");
  });
});
