import { screen, within } from "@testing-library/react";

import { mockFetch, shellRoutes } from "@/test/fixtures";
import { renderApp } from "@/test/render";

const catalog = [
  { key: "candidates", title: "Full candidate dataset", description: "Every candidate.", group: "Candidates", formats: ["csv", "xlsx"] },
  { key: "submissions-valid", title: "Valid submissions", description: "Accepted entries.", group: "Submissions", formats: ["csv", "xlsx"] },
  { key: "workbook", title: "Complete workbook", description: "Everything.", group: "Team & scoring", formats: ["xlsx"] },
];

function setup() {
  mockFetch({ ...shellRoutes, "GET /api/reports": catalog });
  renderApp("/reports");
}

describe("ReportsPage", () => {
  it("lists reports by group with download links", async () => {
    setup();
    const section = await screen.findByRole("region", { name: "Submissions" });
    const item = within(section).getByRole("listitem", { name: "Valid submissions" });
    expect(within(item).getByRole("link", { name: "Download Valid submissions as Excel" })).toHaveAttribute(
      "href",
      "/api/reports/submissions-valid?format=xlsx",
    );
    expect(within(item).getByRole("link", { name: "Download Valid submissions as CSV" })).toHaveAttribute(
      "href",
      "/api/reports/submissions-valid?format=csv",
    );
  });

  it("offers Excel only where CSV cannot hold the report", async () => {
    setup();
    const item = await screen.findByRole("listitem", { name: "Complete workbook" });
    expect(within(item).queryByRole("link", { name: /as CSV/ })).not.toBeInTheDocument();
    expect(within(item).getByRole("link", { name: /as Excel/ })).toBeInTheDocument();
  });

  it("explains timezones, formula protection and where imports live", async () => {
    setup();
    expect(await screen.findByText(/Asia\/Jakarta/)).toBeInTheDocument();
    expect(screen.getByText(/formula/i)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /import candidates/i })).toHaveAttribute("href", "/candidates/import");
  });
});
