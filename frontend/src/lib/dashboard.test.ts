import { dashboardFixture, emptyDashboard } from "@/test/fixtures";

import { isEmptyDashboard, outcomeSegments, pipelineRows, topCategories } from "./dashboard";

describe("outcomeSegments", () => {
  it("returns all four official outcomes in fixed order with shares", () => {
    const segments = outcomeSegments(dashboardFixture().official);
    expect(segments.map((s) => s.key)).toEqual(["valid", "pending", "rejected", "duplicate"]);
    expect(segments.map((s) => s.value)).toEqual([3, 1, 1, 1]);
    expect(segments[0].share).toBeCloseTo(0.5);
  });

  it("gives zero shares when nothing was submitted", () => {
    expect(outcomeSegments(emptyDashboard().official).every((s) => s.share === 0)).toBe(true);
  });
});

describe("pipelineRows", () => {
  it("lists internal stages in workflow order", () => {
    const rows = pipelineRows({ Discarded: 1, New: 3, Approved: 2 });
    expect(rows.map((r) => r.status)).toEqual([
      "New",
      "Investigating",
      "Needs Evidence",
      "Approved",
      "Ready to Submit",
      "Discarded",
    ]);
    expect(rows.find((r) => r.status === "Investigating")?.count).toBe(0);
  });
});

describe("topCategories", () => {
  it("keeps the largest categories and folds the rest into Other", () => {
    const rows = [
      { category: "A", count: 9 },
      { category: "B", count: 5 },
      { category: "C", count: 2 },
      { category: "D", count: 1 },
    ];
    expect(topCategories(rows, 2)).toEqual([
      { category: "A", count: 9 },
      { category: "B", count: 5 },
      { category: "Other", count: 3 },
    ]);
  });

  it("does not add Other when everything fits", () => {
    expect(topCategories([{ category: "A", count: 1 }], 6)).toEqual([{ category: "A", count: 1 }]);
  });
});

describe("isEmptyDashboard", () => {
  it("detects a fresh workspace", () => {
    expect(isEmptyDashboard(emptyDashboard())).toBe(true);
    expect(isEmptyDashboard(dashboardFixture())).toBe(false);
  });
});
