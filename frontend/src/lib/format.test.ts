import { formatCount, formatDateTime, formatDay, formatPercent } from "./format";

describe("formatCount", () => {
  it("prints full numbers below 10,000", () => {
    expect(formatCount(0)).toBe("0");
    expect(formatCount(1284)).toBe("1,284");
  });
  it("compacts large numbers", () => {
    expect(formatCount(12_900)).toBe("12.9K");
    expect(formatCount(4_200_000)).toBe("4.2M");
  });
});

describe("formatPercent", () => {
  it("formats ratios with one decimal", () => {
    expect(formatPercent(0.3333)).toBe("33.3%");
    expect(formatPercent(1)).toBe("100%");
  });
  it("uses an em dash when there is no rate yet", () => {
    expect(formatPercent(null)).toBe("—");
    expect(formatPercent(undefined)).toBe("—");
  });
});

describe("formatDateTime", () => {
  it("keeps seconds (tie-break precision) in the given zone", () => {
    const text = formatDateTime("2026-11-30T10:15:42+07:00", "Asia/Jakarta");
    expect(text).toContain("30 Nov 2026");
    expect(text).toContain("10:15:42");
  });
  it("converts to the requested zone", () => {
    expect(formatDateTime("2026-11-30T03:15:42Z", "Asia/Jakarta")).toContain("10:15:42");
  });
  it("shows an em dash for missing values", () => {
    expect(formatDateTime(null)).toBe("—");
  });
});

describe("formatDay", () => {
  it("formats a calendar date without timezone drift", () => {
    expect(formatDay("2026-11-30")).toBe("30 Nov");
    expect(formatDay("2026-01-01")).toBe("1 Jan");
  });
});
