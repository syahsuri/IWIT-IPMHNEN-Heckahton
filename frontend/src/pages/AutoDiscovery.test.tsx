import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { DEFAULT_KEYWORDS, KEYWORDS_STORAGE_KEY, parseKeywords, REVIEW_LINK } from "@/components/discovery/AutoDiscovery";
import { autoJobFixture, autoRoutes } from "@/test/autoFixtures";
import { mockFetch, reply, shellRoutes, type MockRequest } from "@/test/fixtures";
import { renderApp } from "@/test/render";

const last = (calls: MockRequest[], method: string, path: string) => calls.filter((c) => c.method === method && c.path === path).at(-1);

function setup(routes: Record<string, unknown> = {}) {
  const mock = mockFetch({
    ...shellRoutes,
    "GET /api/candidates/facets": { categories: [], researchers: [], discovery_sources: [] },
    ...autoRoutes,
    ...routes,
  });
  renderApp("/discovery?tab=auto");
  return mock;
}

beforeEach(() => localStorage.clear());

describe("parseKeywords", () => {
  it("splits, lower-cases, de-duplicates and flags unusable words", () => {
    expect(parseKeywords("Gacor, maxwin\ngacor  ab slot_88")).toEqual({ keywords: ["gacor", "maxwin"], invalid: ["ab", "slot_88"] });
  });
});

describe("Auto-discovery tab", () => {
  it("starts a crt.sh batch with the default keywords and remembers edits", async () => {
    const { calls } = setup({ "POST /api/auto/crtsh": reply(202, autoJobFixture({ id: "new1", status: "running", message: "crt.sh: 'gacor' (1/8)" })) });
    const keywords = await screen.findByLabelText("Keywords");
    expect(keywords).toHaveValue(DEFAULT_KEYWORDS.join("\n"));
    await userEvent.clear(keywords);
    await userEvent.type(keywords, "gacor, ab");
    expect(screen.getByText("Not usable: ab")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Start crt.sh batch" })).toBeDisabled();
    await userEvent.type(keywords, "cde");
    expect(localStorage.getItem(KEYWORDS_STORAGE_KEY)).toBe("gacor, abcde");
    await userEvent.click(screen.getByRole("button", { name: "Start crt.sh batch" }));
    await waitFor(() =>
      expect(last(calls, "POST", "/api/auto/crtsh")?.body).toEqual({
        keywords: ["gacor", "abcde"], days: 30, max_per_keyword: 50, category: "Judi Online", assess: false,
      }),
    );
  });

  it("starts a snowball from the chosen seeds", async () => {
    const { calls } = setup({ "POST /api/auto/snowball": reply(202, autoJobFixture({ id: "s1", kind: "snowball", status: "running" })) });
    const seeds = await screen.findByRole("list", { name: /Seeds/ });
    expect(within(seeds).getAllByRole("listitem")).toHaveLength(2);
    expect(screen.getByText("Seeds (2 of 2)")).toBeInTheDocument();
    await userEvent.click(within(seeds).getByRole("checkbox", { name: "Use slot-b.net as a seed" }));
    await userEvent.click(screen.getByRole("button", { name: "Start snowball" }));
    await waitFor(() =>
      expect(last(calls, "POST", "/api/auto/snowball")?.body).toEqual({ seed_ids: ["CAN-000001"], depth: 2, max_domains: 100, max_seeds: 100, assess: false }),
    );
  });

  it("asks for AI assessment only when the AI is configured", async () => {
    const { calls } = setup({
      "GET /api/ai/status": { configured: true, model: "deepseek-chat", provider: "api.deepseek.com" },
      "POST /api/auto/snowball": reply(202, autoJobFixture({ id: "s2", kind: "snowball", status: "running" })),
    });
    await screen.findByRole("list", { name: /Seeds/ });
    const toggles = await screen.findAllByRole("switch", { name: "AI-assess new candidates" });
    expect(toggles).toHaveLength(2);
    await waitFor(() => expect(toggles[1]).toBeChecked());
    await userEvent.click(screen.getByRole("button", { name: "Start snowball" }));
    await waitFor(() => expect(last(calls, "POST", "/api/auto/snowball")?.body).toMatchObject({ seed_ids: ["CAN-000001", "CAN-000002"], assess: true }));
  });

  it("explains when there are no seeds", async () => {
    setup({ "GET /api/auto/seeds": [] });
    expect(await screen.findByText(/No seeds yet/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Start snowball" })).toBeDisabled();
  });

  it("shows a running job with progress and stops it", async () => {
    const running = autoJobFixture({ id: "run1", status: "running", finished_at: null, message: "crt.sh: 'maxwin' (2/8)" });
    const { calls } = setup({
      "GET /api/auto/jobs": [running],
      "POST /api/auto/jobs/run1/stop": { ...running, status: "stopping" },
    });
    const runs = await screen.findByRole("region", { name: "Auto-discovery runs" });
    expect(await within(runs).findByText("crt.sh: 'maxwin' (2/8)")).toBeInTheDocument();
    const progress = within(runs).getByRole("list", { name: "Progress of crt.sh batch" });
    expect(within(progress).getByText("new").parentElement).toHaveTextContent("9 new");
    // the source's own start button is locked while it runs
    expect(screen.getByRole("button", { name: "crt.sh batch running" })).toBeDisabled();
    await userEvent.click(within(runs).getByRole("button", { name: "Stop crt.sh batch" }));
    await waitFor(() => expect(last(calls, "POST", "/api/auto/jobs/run1/stop")).toBeDefined());
    expect(within(runs).getByRole("link", { name: /Review reachable candidates/ })).toHaveAttribute("href", REVIEW_LINK);
  });

  it("lists hosts rejected by the quality gate and run warnings", async () => {
    setup({ "GET /api/auto/jobs": [autoJobFixture({ warnings: ["'play' is a generic word"] })] });
    const runs = await screen.findByRole("region", { name: "Auto-discovery runs" });
    const progress = await within(runs).findByRole("list", { name: "Progress of crt.sh batch" });
    expect(within(progress).getByText("rejected").parentElement).toHaveTextContent("5 rejected");
    expect(within(runs).getByText("Warning: 'play' is a generic word")).toBeInTheDocument();
    await userEvent.click(within(runs).getByText(/Rejected by the quality gate \(1\)/));
    const rejected = within(runs).getByRole("list", { name: "Rejected hosts of crt.sh batch" });
    expect(rejected).toHaveTextContent("gacor-dead.com");
    expect(rejected).toHaveTextContent("Down (connection refused)");
  });

  it("warns about generic crt.sh keywords while typing", async () => {
    setup();
    const keywords = await screen.findByLabelText("Keywords");
    await userEvent.clear(keywords);
    await userEvent.type(keywords, "play, gacor");
    expect(screen.getByText(/Generic word: play/)).toBeInTheDocument();
  });

  it("reports a conflict from the server", async () => {
    setup({ "POST /api/auto/crtsh": reply(409, { detail: "A crtsh job is already running.", code: "job_running" }) });
    await userEvent.click(await screen.findByRole("button", { name: "Start crt.sh batch" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("already running");
  });

  it("lists the performance per source", async () => {
    setup();
    const table = await screen.findByRole("table", { name: "Which sources pay off" });
    const row = within(table).getByRole("row", { name: /Auto: crt.sh batch/ });
    expect(row).toHaveTextContent("Auto: crt.sh batch94211");
  });
});
