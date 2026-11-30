import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { mockFetch, pageOf, shellRoutes, type MockRequest } from "@/test/fixtures";
import { renderApp } from "@/test/render";

const info = {
  version: "0.1.0",
  data_dir: "D:\\Repository Code\\IWIT\\data",
  timezone: "Asia/Jakarta",
  backup_retention: 50,
  row_counts: { candidates: 120, submissions: 14, team_members: 4, evidence: 30, research_sources: 3, activity_logs: 410 },
};

const okReport = { checked_at: "2026-11-30T12:00:00+07:00", ok: true, counts: { error: 0, warning: 0, info: 0 }, tables: {}, issues: [] };
const badReport = {
  checked_at: "2026-11-30T12:00:00+07:00",
  ok: false,
  counts: { error: 1, warning: 1, info: 0 },
  tables: {},
  issues: [
    { severity: "error", table: "candidates", code: "duplicate_id", message: "Id 'CAN-000002' appears 2 times (lines 3, 4).", record_id: null, line: 3 },
    {
      severity: "warning",
      table: "candidates",
      code: "normalized_url_mismatch",
      message: "Stored normalized URL 'TokoBudi.id' should be 'tokobudi.id'.",
      record_id: "CAN-000001",
      line: null,
    },
  ],
};

const backup = (table: string, snapshot: string, reason: string) => ({
  id: `${table}/${snapshot}__${reason}.csv`,
  table,
  filename: `${snapshot}__${reason}.csv`,
  created_at: "2026-11-30T05:00:00Z",
  reason,
  size: 2048,
  snapshot,
});
const SNAP = "20261130T050000000000Z";
const backups = [
  backup("candidates", SNAP, "checkpoint"),
  backup("submissions", SNAP, "checkpoint"),
  backup("candidates", "20261129T010000000000Z", "delete"),
];

const activity = pageOf(
  [
    { id: "LOG-000002", timestamp: "2026-11-30T11:00:00+07:00", actor: "Budi", action: "submission.created", entity_type: "submission", entity_id: "SUB-000001", details: "tokobudi.id" },
    { id: "LOG-000001", timestamp: "2026-11-30T10:00:00+07:00", actor: "Ani", action: "candidate.created", entity_type: "candidate", entity_id: "CAN-000001", details: "tokobudi.id" },
  ],
  60,
  1,
  50,
);

function setup(routes: Record<string, unknown> = {}) {
  const mock = mockFetch({
    ...shellRoutes,
    "GET /api/system/info": info,
    "GET /api/system/consistency": okReport,
    "GET /api/system/backups": backups,
    "GET /api/activity": activity,
    ...routes,
  });
  renderApp("/system");
  return mock;
}

const calls = (all: MockRequest[], method: string, path: string) => all.filter((c) => c.method === method && c.path === path);

describe("SystemPage", () => {
  it("shows where data lives and how much there is", async () => {
    setup();
    const storage = await screen.findByRole("region", { name: "Storage" });
    expect(await within(storage).findByText(/IWIT\\data/)).toBeInTheDocument();
    expect(within(storage).getByText("120")).toBeInTheDocument();
    expect(within(storage).getByText(/50 per table/)).toBeInTheDocument();
  });

  it("runs the data check and reports a clean state", async () => {
    setup();
    const check = await screen.findByRole("region", { name: "Data check" });
    expect(await within(check).findByText(/no problems found/i)).toBeInTheDocument();
  });

  it("lists problems by severity with a fix for repairable ones", async () => {
    let fixed = false;
    const { calls: all } = setup({
      "GET /api/system/consistency": () => (fixed ? okReport : badReport),
      "POST /api/system/repair": () => {
        fixed = true;
        return { changed: { normalized_urls: 1 } };
      },
    });
    const check = await screen.findByRole("region", { name: "Data check" });
    expect(await within(check).findByText(/appears 2 times/)).toBeInTheDocument();
    expect(within(check).getAllByText("Error").length).toBeGreaterThan(0);
    expect(within(check).getByRole("link", { name: "CAN-000001" })).toHaveAttribute("href", "/candidates/CAN-000001");
    await userEvent.click(within(check).getByRole("button", { name: /recalculate normalized urls/i }));
    await waitFor(() => expect(calls(all, "POST", "/api/system/repair")[0]?.body).toEqual({ actions: ["normalized_urls"] }));
    expect(await within(check).findByText(/no problems found/i)).toBeInTheDocument();
    expect(within(check).getByText(/1 record/)).toBeInTheDocument();
  });

  it("backs up all tables as one snapshot", async () => {
    const { calls: all } = setup({ "POST /api/system/backups": [] });
    const section = await screen.findByRole("region", { name: "Backups" });
    await userEvent.type(within(section).getByLabelText("Reason"), "before import");
    await userEvent.click(within(section).getByRole("button", { name: /back up all tables/i }));
    await waitFor(() => expect(calls(all, "POST", "/api/system/backups")[0]?.body).toEqual({ reason: "before import" }));
  });

  it("groups backups by snapshot and restores a whole snapshot after confirmation", async () => {
    const { calls: all } = setup({ "POST /api/system/restore-snapshot": { snapshot: SNAP, tables: ["candidates", "submissions"] } });
    const section = await screen.findByRole("region", { name: "Backups" });
    const snapshot = await within(section).findByRole("listitem", { name: /checkpoint/ });
    expect(snapshot).toHaveTextContent("2 tables");
    await userEvent.click(within(snapshot).getByRole("button", { name: /restore all/i }));
    const confirm = await screen.findByRole("alertdialog");
    expect(confirm).toHaveTextContent(/backed up first/i);
    await userEvent.click(within(confirm).getByRole("button", { name: "Restore snapshot" }));
    await waitFor(() => expect(calls(all, "POST", "/api/system/restore-snapshot")[0]?.body).toEqual({ snapshot: SNAP }));
  });

  it("restores and downloads a single table backup", async () => {
    const { calls: all } = setup({ "POST /api/system/restore": { restored: backups[2].id, table: "candidates" } });
    const section = await screen.findByRole("region", { name: "Backups" });
    const item = await within(section).findByRole("listitem", { name: /delete/ });
    expect(within(item).getByRole("link", { name: "Download candidates backup" })).toHaveAttribute(
      "href",
      `/api/system/backups/${backups[2].id}`,
    );
    await userEvent.click(within(item).getByRole("button", { name: "Restore candidates" }));
    await userEvent.click(within(await screen.findByRole("alertdialog")).getByRole("button", { name: "Restore table" }));
    await waitFor(() => expect(calls(all, "POST", "/api/system/restore")[0]?.body).toEqual({ backup_id: backups[2].id }));
  });

  it("shows the activity log with filters and paging", async () => {
    const { calls: all } = setup();
    const section = await screen.findByRole("region", { name: "Activity log" });
    expect(await within(section).findByText("submission.created")).toBeInTheDocument();
    expect(within(section).getByRole("link", { name: "CAN-000001" })).toHaveAttribute("href", "/candidates/CAN-000001");
    await userEvent.click(within(section).getByRole("combobox", { name: "Filter by person" }));
    await userEvent.click(await screen.findByRole("option", { name: "Budi" }));
    await waitFor(() => expect(calls(all, "GET", "/api/activity").at(-1)?.query.get("actor")).toBe("Budi"));
    await userEvent.click(within(section).getByRole("button", { name: "Next page" }));
    await waitFor(() => expect(calls(all, "GET", "/api/activity").at(-1)?.query.get("page")).toBe("2"));
  });
});
