import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { dashboardFixture, emptyDashboard, mockFetch, reply } from "@/test/fixtures";
import { renderWithProviders } from "@/test/render";

import DashboardPage from "./DashboardPage";

const systemInfo = { version: "0.1.0", data_dir: "x", timezone: "Asia/Jakarta", backup_retention: 50, row_counts: {} };

function setup(dashboard: unknown) {
  mockFetch({ "GET /api/dashboard": dashboard, "GET /api/system/info": systemInfo });
  return renderWithProviders(<DashboardPage />);
}

describe("DashboardPage", () => {
  it("leads with confirmed points and the final-point submission time", async () => {
    setup(dashboardFixture());
    const hero = await screen.findByRole("region", { name: /^confirmed points$/i });
    expect(within(hero).getByText("3")).toBeInTheDocument();
    expect(within(hero).getByText(/contoh-judi\.id\/promo/)).toBeInTheDocument();
    expect(within(hero).getByText(/10:15:42/)).toBeInTheDocument();
  });

  it("separates internal pipeline numbers from official results", async () => {
    setup(dashboardFixture());
    const internal = await screen.findByRole("region", { name: /research pipeline/i });
    expect(within(internal).getByText("Internally approved")).toBeInTheDocument();
    expect(within(internal).getByText("12")).toBeInTheDocument();
    const official = screen.getByRole("region", { name: /official results/i });
    expect(within(official).getByText("60%")).toBeInTheDocument();
    expect(within(official).getByText(/External duplicate/)).toBeInTheDocument();
  });

  it("links pipeline tiles to the matching filtered views", async () => {
    setup(dashboardFixture());
    const internal = await screen.findByRole("region", { name: /research pipeline/i });
    const href = (name: RegExp) => within(internal).getByRole("link", { name }).getAttribute("href")!;
    const ready = new URLSearchParams(href(/ready to submit/i).split("?")[1]);
    expect(href(/ready to submit/i).startsWith("/candidates?")).toBe(true);
    expect(ready.get("internal_status")).toBe("Ready to Submit");
    expect(ready.get("submission_status")).toBe("Not Submitted");
    expect(href(/internal duplicates/i)).toBe("/candidates?duplicates_only=true");
    expect(href(/^Submitted/)).toBe("/submissions");
    const approved = new URLSearchParams(href(/internally approved/i).split("?")[1]);
    expect(approved.getAll("internal_status")).toEqual(["Approved", "Ready to Submit"]);
  });

  it("explains that only Valid entries score", async () => {
    setup(dashboardFixture());
    expect(await screen.findByText(/only officially valid entries count/i)).toBeInTheDocument();
  });

  it("lists team performance", async () => {
    setup(dashboardFixture());
    const table = await screen.findByRole("table", { name: /team performance/i });
    const rows = within(table).getAllByRole("row");
    expect(rows).toHaveLength(3);
    expect(within(rows[1]).getByText("Ani")).toBeInTheDocument();
  });

  it("offers a table view for charts", async () => {
    setup(dashboardFixture());
    const card = await screen.findByRole("region", { name: /category distribution/i });
    await userEvent.click(within(card).getByRole("button", { name: /table/i }));
    const table = within(card).getByRole("table");
    expect(within(table).getByText("Gambling")).toBeInTheDocument();
    expect(within(table).getByText("7")).toBeInTheDocument();
  });

  it("warns about unreadable rows", async () => {
    const data = dashboardFixture();
    data.candidates.invalid_rows = 2;
    setup(data);
    expect(await screen.findByText(/2 rows could not be read/i)).toBeInTheDocument();
  });

  it("guides a fresh workspace", async () => {
    setup(emptyDashboard());
    expect(await screen.findByText(/no research recorded yet/i)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /add team members/i })).toHaveAttribute("href", "/team");
  });

  it("shows an error with retry when the API fails", async () => {
    mockFetch({
      "GET /api/dashboard": reply(500, { detail: "Disk full", code: "storage_error" }),
      "GET /api/system/info": systemInfo,
    });
    renderWithProviders(<DashboardPage />);
    expect(await screen.findByText(/Disk full/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /retry/i })).toBeInTheDocument();
  });
});
