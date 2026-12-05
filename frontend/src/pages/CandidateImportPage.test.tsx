import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { importPreviewFixture, mockFetch, pageOf, reply, shellRoutes, type MockRequest } from "@/test/fixtures";
import { renderApp } from "@/test/render";

const file = () => new File(["Website,Category\nbaru-judi.id,Gambling\n"], "batch.csv", { type: "text/csv" });

function setup(routes: Record<string, unknown> = {}) {
  const mock = mockFetch({
    ...shellRoutes,
    "POST /api/import/candidates/preview": importPreviewFixture(),
    "GET /api/candidates": pageOf([]),
    "GET /api/candidates/facets": { categories: [], researchers: [], discovery_sources: [] },
    ...routes,
  });
  renderApp("/candidates/import");
  return mock;
}

async function uploadFile() {
  await userEvent.upload(await screen.findByLabelText(/choose a csv or excel file/i), file());
}

describe("CandidateImportPage", () => {
  it("offers templates and says nothing is saved before confirming", async () => {
    setup();
    expect(await screen.findByRole("heading", { level: 1, name: "Import candidates" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /excel template/i })).toHaveAttribute("href", "/api/import/candidates/template?format=xlsx");
    expect(screen.getByRole("link", { name: /csv template/i })).toHaveAttribute("href", "/api/import/candidates/template?format=csv");
    expect(screen.getByText(/nothing is saved until you confirm/i)).toBeInTheDocument();
  });

  it("uploads the file for a preview and shows what would happen", async () => {
    const { calls } = setup();
    await uploadFile();
    const summary = await screen.findByRole("region", { name: "Import summary" });
    expect(within(summary).getByText("New")).toBeInTheDocument();
    expect(within(summary).getByText("Already recorded")).toBeInTheDocument();
    const post = calls.find((c) => c.path === "/api/import/candidates/preview")!;
    expect(post.body).toBeInstanceOf(FormData);
    expect((post.body as FormData).get("file")).toBeInstanceOf(File);

    const table = screen.getByRole("table", { name: "Import preview" });
    expect(within(table).getByText("localhost URLs are not allowed.")).toBeInTheDocument();
    expect(within(table).getByRole("link", { name: "CAN-000001" })).toHaveAttribute("href", "/candidates/CAN-000001");
    expect(within(table).getByText(/same as row 2/i)).toBeInTheDocument();
    expect(within(table).getByText(/Ghost/)).toBeInTheDocument();
    expect(screen.getByText(/derived/i)).toBeInTheDocument();
  });

  it("imports only new rows by default", async () => {
    const { calls } = setup({
      "POST /api/import/candidates/commit": {
        created: 2,
        skipped_duplicates: 2,
        skipped_invalid: 1,
        created_ids: ["CAN-000002", "CAN-000003"],
        file_name: "batch.csv",
      },
    });
    await uploadFile();
    await userEvent.click(await screen.findByRole("button", { name: "Import 2 new" }));
    expect(await screen.findByText("2 candidates imported")).toBeInTheDocument();
    expect(screen.getByText(/backup/i)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "View candidates" })).toHaveAttribute("href", "/candidates");
    const commit = calls.find((c) => c.path === "/api/import/candidates/commit")!;
    expect(commit.body).toEqual({ token: "0123456789abcdef0123456789abcdef", include_duplicates: false, update_existing: true });
  });

  it("can include internal duplicates", async () => {
    const commits: MockRequest[] = [];
    setup({
      "POST /api/import/candidates/commit": (req: MockRequest) => {
        commits.push(req);
        return { created: 4, skipped_duplicates: 0, skipped_invalid: 1, created_ids: [], file_name: "batch.csv" };
      },
    });
    await uploadFile();
    await userEvent.click(await screen.findByRole("checkbox", { name: /merge newer info/i }));
    await userEvent.click(screen.getByRole("checkbox", { name: /also import rows already recorded/i }));
    await userEvent.click(screen.getByRole("button", { name: "Import 4 new" }));
    await waitFor(() => expect(commits).toHaveLength(1));
    expect(commits[0].body).toMatchObject({ include_duplicates: true, update_existing: false });
  });

  it("merges a teammate's newer info into existing candidates", async () => {
    const base = importPreviewFixture();
    const updateRow = {
      ...base.rows[1],
      status: "update" as const,
      changes: [{ field: "internal_status", old: "New", new: "Approved" }],
    };
    const commits: MockRequest[] = [];
    setup({
      "POST /api/import/candidates/preview": importPreviewFixture({
        counts: { new: 0, update: 1, duplicate_existing: 0, duplicate_in_file: 0, invalid: 0 },
        rows: [updateRow],
        total_rows: 1,
      }),
      "POST /api/import/candidates/commit": (req: MockRequest) => {
        commits.push(req);
        return { created: 0, updated: 1, unchanged: 0, skipped_duplicates: 0, skipped_invalid: 0, created_ids: [], file_name: "batch.csv" };
      },
    });
    await uploadFile();
    expect(await screen.findByText("Will update", { selector: "dt" })).toBeInTheDocument();
    expect(screen.getByText(/New → Approved/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Import 0 new, update 1" }));
    expect(await screen.findByText("0 candidates imported, 1 updated")).toBeInTheDocument();
    expect(commits[0].body).toMatchObject({ update_existing: true });
  });

  it("offers an export for exchanging with a teammate", async () => {
    setup();
    expect(await screen.findByRole("link", { name: /export my candidates/i })).toHaveAttribute("href", "/api/reports/candidates?format=csv");
  });

  it("disables importing when no row is importable", async () => {
    setup({
      "POST /api/import/candidates/preview": importPreviewFixture({
        counts: { new: 0, duplicate_existing: 0, duplicate_in_file: 0, invalid: 1 },
        rows: [importPreviewFixture().rows[3]],
        total_rows: 1,
      }),
    });
    await uploadFile();
    expect(await screen.findByRole("button", { name: "Import 0 new" })).toBeDisabled();
  });

  it("shows file problems from the API", async () => {
    setup({
      "POST /api/import/candidates/preview": reply(422, {
        detail: "No URL column found. Name it 'Original URL', 'URL' or 'Website'.",
        code: "missing_url_column",
      }),
    });
    await uploadFile();
    expect(await screen.findByRole("alert")).toHaveTextContent("No URL column found");
  });

  it("reports an expired preview on commit", async () => {
    setup({
      "POST /api/import/candidates/commit": reply(404, { detail: "This import preview has expired.", code: "import_not_found" }),
    });
    await uploadFile();
    await userEvent.click(await screen.findByRole("button", { name: "Import 2 new" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("expired");
  });

  it("starts over with another file", async () => {
    setup();
    await uploadFile();
    await userEvent.click(await screen.findByRole("button", { name: "Upload a different file" }));
    expect(await screen.findByLabelText(/choose a csv or excel file/i)).toBeInTheDocument();
  });
});
