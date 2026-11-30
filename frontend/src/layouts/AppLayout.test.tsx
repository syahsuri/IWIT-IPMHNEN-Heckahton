import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { AppRoutes } from "@/App";
import { getActor } from "@/services/api";
import { dashboardFixture, mockFetch } from "@/test/fixtures";
import { renderWithProviders } from "@/test/render";

const team = [
  { id: "MEM-000001", name: "Ani", role: "Lead", assigned_category: "", active: true, created_at: "2026-11-01T00:00:00+07:00", stats: {} },
];

function setup(route = "/") {
  mockFetch({
    "GET /api/health": { status: "ok", version: "0.1.0", tables: {} },
    "GET /api/dashboard": dashboardFixture(),
    "GET /api/team": team,
    "GET /api/system/info": { version: "0.1.0", data_dir: "x", timezone: "Asia/Jakarta", backup_retention: 50, row_counts: {} },
    "POST /api/urls/check": {
      original: "https://www.TokoBudi.id/",
      valid: true,
      normalized: "tokobudi.id",
      domain: "tokobudi.id",
      error_code: null,
      error_message: null,
      is_internal_duplicate: false,
      candidate_matches: [],
      submission_matches: [],
      scope: "internal",
      note: "Internal check only: whether a URL was already claimed is known only from the official competition platform.",
    },
  });
  return renderWithProviders(<AppRoutes />, { route });
}

describe("AppLayout", () => {
  it("renders the main navigation with the current page marked", async () => {
    setup("/");
    const nav = screen.getByRole("navigation", { name: /main/i });
    for (const label of ["Dashboard", "Candidates", "Research", "Submissions", "Team", "Reports", "System"]) {
      expect(within(nav).getByRole("link", { name: new RegExp(label) })).toBeInTheDocument();
    }
    expect(within(nav).getByRole("link", { name: /Dashboard/ })).toHaveAttribute("aria-current", "page");
  });

  it("navigates between sections", async () => {
    setup("/");
    await userEvent.click(within(screen.getByRole("navigation", { name: /main/i })).getByRole("link", { name: /Submissions/ }));
    expect(await screen.findByRole("heading", { level: 1, name: "Submissions" })).toBeInTheDocument();
  });

  it("shows backend status", async () => {
    setup("/");
    expect(await screen.findByText(/API online/i)).toBeInTheDocument();
  });

  it("toggles the theme", async () => {
    setup("/");
    await userEvent.click(screen.getByRole("button", { name: /dark theme/i }));
    expect(document.documentElement.classList.contains("dark")).toBe(true);
  });

  it("lets the user pick who is acting", async () => {
    setup("/");
    const picker = await screen.findByRole("combobox", { name: /acting as/i });
    await userEvent.click(picker);
    await userEvent.click(await screen.findByRole("option", { name: "Ani" }));
    await waitFor(() => expect(getActor()).toBe("Ani"));
    expect(localStorage.getItem("iwit.actor")).toBe("Ani");
  });

  it("checks a URL from the top bar without claiming global availability", async () => {
    setup("/");
    await userEvent.type(screen.getByRole("textbox", { name: /check url/i }), "https://www.TokoBudi.id/{Enter}");
    expect(await screen.findByText("tokobudi.id")).toBeInTheDocument();
    expect(screen.getByText(/not in this team's records/i)).toBeInTheDocument();
    expect(screen.getByText(/official competition platform/i)).toBeInTheDocument();
  });

  it("names the browser tab after the page", async () => {
    setup("/");
    await screen.findByRole("heading", { level: 1, name: "Dashboard" });
    await waitFor(() => expect(document.title).toBe("Dashboard · IWIT"));
    await userEvent.click(within(screen.getByRole("navigation", { name: /main/i })).getByRole("link", { name: /Team/ }));
    await waitFor(() => expect(document.title).toBe("Team · IWIT"));
  });

  it("shows a not-found page for unknown routes", async () => {
    setup("/nowhere");
    expect(await screen.findByRole("heading", { name: /page not found/i })).toBeInTheDocument();
  });
});
