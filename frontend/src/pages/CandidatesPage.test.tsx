import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import {
  candidateDetailFixture,
  candidateFixture,
  mockFetch,
  pageOf,
  reply,
  shellRoutes,
  type MockRequest,
} from "@/test/fixtures";
import { renderApp } from "@/test/render";

const alpha = candidateFixture();
const beta = candidateFixture({
  id: "CAN-000002",
  original_url: "beta-slot.id/daftar",
  normalized_url: "beta-slot.id/daftar",
  domain: "beta-slot.id",
  researcher: "Budi",
  internal_status: "Approved",
  priority: "High",
});
const dup = candidateFixture({
  id: "CAN-000003",
  original_url: "tokobudi.id",
  researcher: "",
  duplicate: { is_duplicate: true, group_size: 2, first_record_id: "CAN-000001", is_first: false },
});

const facets = { categories: ["Gambling", "Phishing"], researchers: ["Ani", "Budi"], discovery_sources: ["Search engine"] };

const urlCheck = {
  original: "https://www.Baru-Judi.id/?x=1",
  valid: true,
  normalized: "baru-judi.id",
  domain: "baru-judi.id",
  error_code: null,
  error_message: null,
  is_internal_duplicate: false,
  candidate_matches: [],
  submission_matches: [],
  scope: "internal",
  note: "Internal check only.",
};

function setup(routes: Record<string, unknown> = {}, route = "/candidates") {
  const mock = mockFetch({
    ...shellRoutes,
    "GET /api/candidates": pageOf([alpha, beta, dup], 60),
    "GET /api/candidates/facets": facets,
    "POST /api/urls/check": urlCheck,
    ...routes,
  });
  renderApp(route);
  return mock;
}

const listCalls = (calls: MockRequest[]) => calls.filter((c) => c.method === "GET" && c.path === "/api/candidates");
const lastList = (calls: MockRequest[]) => listCalls(calls).at(-1)!;

describe("CandidatesPage", () => {
  it("lists candidates with review status, researcher and duplicate marker", async () => {
    setup();
    const table = await screen.findByRole("table", { name: "Candidates" });
    expect(within(table).getByRole("link", { name: "beta-slot.id/daftar" })).toHaveAttribute("href", "/candidates/CAN-000002");
    expect(within(table).getByText("Budi")).toBeInTheDocument();
    expect(within(table).getByText("Approved")).toBeInTheDocument();
    expect(within(table).getByText("Internal duplicate")).toBeInTheDocument();
    expect(within(table).getByText("Unassigned")).toBeInTheDocument();
    expect(screen.getByText("1–25 of 60")).toBeInTheDocument();
  });

  it("searches after typing", async () => {
    const { calls } = setup();
    await screen.findByRole("table", { name: "Candidates" });
    await userEvent.type(screen.getByRole("searchbox", { name: "Search candidates" }), "judi");
    await waitFor(() => expect(lastList(calls).query.get("search")).toBe("judi"));
    expect(lastList(calls).query.get("page")).toBe("1");
  });

  it("filters by category", async () => {
    const { calls } = setup();
    await screen.findByRole("table", { name: "Candidates" });
    await userEvent.click(within(screen.getByRole("group", { name: "Filters" })).getByRole("button", { name: /^Category/ }));
    await userEvent.click(await screen.findByRole("checkbox", { name: "Gambling" }));
    await waitFor(() => expect(lastList(calls).query.getAll("category")).toEqual(["Gambling"]));
    expect(screen.getByRole("button", { name: /clear filters/i })).toBeInTheDocument();
  });

  it("sorts by discovery date from the column header", async () => {
    const { calls } = setup();
    const table = await screen.findByRole("table", { name: "Candidates" });
    await userEvent.click(within(table).getByRole("button", { name: /Discovered/ }));
    await waitFor(() => expect(lastList(calls).query.get("sort")).toBe("discovery_date"));
    expect(lastList(calls).query.get("order")).toBe("desc");
    await userEvent.click(within(table).getByRole("button", { name: /Discovered/ }));
    await waitFor(() => expect(lastList(calls).query.get("order")).toBe("asc"));
  });

  it("pages through results", async () => {
    const { calls } = setup();
    await screen.findByRole("table", { name: "Candidates" });
    await userEvent.click(screen.getByRole("button", { name: "Next page" }));
    await waitFor(() => expect(lastList(calls).query.get("page")).toBe("2"));
  });

  it("adds a candidate with live normalization", async () => {
    const { calls } = setup({ "POST /api/candidates": reply(201, candidateFixture({ id: "CAN-000009" })) });
    await screen.findByRole("table", { name: "Candidates" });
    await userEvent.click(screen.getByRole("button", { name: "Add candidate" }));
    const dialog = await screen.findByRole("dialog", { name: "Add candidate" });
    await userEvent.type(within(dialog).getByLabelText("Website URL"), "https://www.Baru-Judi.id/?x=1");
    expect(await within(dialog).findByText("baru-judi.id")).toBeInTheDocument();
    expect(within(dialog).getByText(/not in this team's records/i)).toBeInTheDocument();
    await userEvent.type(within(dialog).getByLabelText("Category"), "Gambling");
    await userEvent.click(within(dialog).getByRole("button", { name: "Save candidate" }));
    await waitFor(() => expect(screen.queryByRole("dialog", { name: "Add candidate" })).not.toBeInTheDocument());
    const post = calls.find((c) => c.method === "POST" && c.path === "/api/candidates")!;
    expect(post.body).toMatchObject({ original_url: "https://www.Baru-Judi.id/?x=1", category: "Gambling" });
  });

  it("offers to save anyway when the URL is already recorded internally", async () => {
    const posts: MockRequest[] = [];
    setup({
      "POST /api/candidates": (req: MockRequest) => {
        posts.push(req);
        return req.query.get("allow_duplicate") === "true"
          ? reply(201, candidateFixture({ id: "CAN-000010" }))
          : reply(409, {
              detail: "'tokobudi.id' is already recorded internally as CAN-000001.",
              code: "internal_duplicate",
              normalized_url: "tokobudi.id",
              matches: [{ id: "CAN-000001", original_url: "https://www.TokoBudi.id/", normalized_url: "tokobudi.id", researcher: "Ani", internal_status: "New" }],
            });
      },
    });
    await screen.findByRole("table", { name: "Candidates" });
    await userEvent.click(screen.getByRole("button", { name: "Add candidate" }));
    const dialog = await screen.findByRole("dialog", { name: "Add candidate" });
    await userEvent.type(within(dialog).getByLabelText("Website URL"), "tokobudi.id");
    await userEvent.click(within(dialog).getByRole("button", { name: "Save candidate" }));
    expect(await within(dialog).findByText(/already recorded internally/i)).toBeInTheDocument();
    expect(within(dialog).getByText("CAN-000001")).toBeInTheDocument();
    await userEvent.click(within(dialog).getByRole("button", { name: "Save anyway" }));
    await waitFor(() => expect(posts).toHaveLength(2));
    expect(posts[1].query.get("allow_duplicate")).toBe("true");
  });

  it("explains the evidence requirement returned by the API", async () => {
    setup({
      "POST /api/candidates": reply(422, {
        detail: "A candidate can only be marked 'Approved' after evidence is documented.",
        code: "evidence_required",
      }),
    });
    await screen.findByRole("table", { name: "Candidates" });
    await userEvent.click(screen.getByRole("button", { name: "Add candidate" }));
    const dialog = await screen.findByRole("dialog", { name: "Add candidate" });
    await userEvent.type(within(dialog).getByLabelText("Website URL"), "baru-judi.id");
    await userEvent.click(within(dialog).getByRole("button", { name: "Save candidate" }));
    expect(await within(dialog).findByRole("alert")).toHaveTextContent(/after evidence is documented/);
  });

  it("deletes a candidate after confirmation", async () => {
    const { calls } = setup({ "DELETE /api/candidates/CAN-000001": reply(204) });
    await screen.findByRole("table", { name: "Candidates" });
    await userEvent.click(screen.getByRole("button", { name: "Actions for tokobudi.id (CAN-000001)" }));
    await userEvent.click(await screen.findByRole("menuitem", { name: "Delete" }));
    const confirm = await screen.findByRole("alertdialog");
    await userEvent.click(within(confirm).getByRole("button", { name: "Delete candidate" }));
    await waitFor(() => expect(calls.some((c) => c.method === "DELETE" && c.path === "/api/candidates/CAN-000001")).toBe(true));
  });

  it("assigns a researcher to selected candidates in bulk", async () => {
    const { calls } = setup({ "PATCH /api/candidates/bulk": { updated: 2, items: [] } });
    await screen.findByRole("table", { name: "Candidates" });
    await userEvent.click(screen.getByRole("checkbox", { name: "Select tokobudi.id (CAN-000001)" }));
    await userEvent.click(screen.getByRole("checkbox", { name: "Select beta-slot.id/daftar (CAN-000002)" }));
    const bar = screen.getByRole("toolbar", { name: "Bulk actions" });
    expect(within(bar).getByText("2 selected")).toBeInTheDocument();
    await userEvent.click(within(bar).getByRole("combobox", { name: "Assign researcher" }));
    await userEvent.click(await screen.findByRole("option", { name: "Budi" }));
    await waitFor(() => {
      const patch = calls.find((c) => c.method === "PATCH" && c.path === "/api/candidates/bulk");
      expect(patch?.body).toEqual({ ids: ["CAN-000001", "CAN-000002"], changes: { researcher: "Budi" } });
    });
  });

  it("opens the detail page from a row", async () => {
    setup({ "GET /api/candidates/CAN-000002": candidateDetailFixture({ ...beta }), "GET /api/activity": pageOf([]) });
    const table = await screen.findByRole("table", { name: "Candidates" });
    await userEvent.click(within(table).getByRole("link", { name: "beta-slot.id/daftar" }));
    expect(await screen.findByRole("heading", { level: 1, name: "beta-slot.id/daftar" })).toBeInTheDocument();
  });

  it("restores filters from the URL", async () => {
    const { calls } = setup({}, "/candidates?category=Phishing&sort=priority&order=asc");
    await screen.findByRole("table", { name: "Candidates" });
    expect(lastList(calls).query.getAll("category")).toEqual(["Phishing"]);
    expect(lastList(calls).query.get("sort")).toBe("priority");
  });

  it("exports the current filtered view", async () => {
    setup({}, "/candidates?category=Phishing&sort=priority");
    await screen.findByRole("table", { name: "Candidates" });
    await userEvent.click(screen.getByRole("button", { name: /export/i }));
    const excel = await screen.findByRole("menuitem", { name: /filtered view.*excel/i });
    const href = excel.getAttribute("href")!;
    expect(href.startsWith("/api/reports/candidates?")).toBe(true);
    const params = new URLSearchParams(href.split("?")[1]);
    expect(params.get("format")).toBe("xlsx");
    expect(params.getAll("category")).toEqual(["Phishing"]);
    expect(params.has("page")).toBe(false);
    expect(screen.getByRole("menuitem", { name: /full dataset.*csv/i })).toHaveAttribute("href", "/api/reports/candidates?format=csv");
  });

  it("links to the import page", async () => {
    setup();
    expect(await screen.findByRole("link", { name: /import/i })).toHaveAttribute("href", "/candidates/import");
  });

  it("shows an empty state", async () => {
    setup({ "GET /api/candidates": pageOf([], 0) });
    expect(await screen.findByText(/no candidates yet/i)).toBeInTheDocument();
  });
});
