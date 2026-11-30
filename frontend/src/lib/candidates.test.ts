import { DEFAULT_QUERY, activeFilterCount, parseQuery, toApiParams, toSearchParams } from "./candidates";

describe("parseQuery", () => {
  it("uses defaults for an empty URL", () => {
    expect(parseQuery(new URLSearchParams())).toEqual(DEFAULT_QUERY);
  });

  it("reads repeated filters, flags and sorting", () => {
    const query = parseQuery(
      new URLSearchParams(
        "category=Gambling&category=Piracy&researcher=&internal_status=Approved&duplicates_only=true&sort=discovery_date&order=asc&page=3&page_size=50&search=judi",
      ),
    );
    expect(query.category).toEqual(["Gambling", "Piracy"]);
    expect(query.researcher).toEqual([""]);
    expect(query.internal_status).toEqual(["Approved"]);
    expect(query.duplicates_only).toBe(true);
    expect(query.sort).toBe("discovery_date");
    expect(query.order).toBe("asc");
    expect(query.page).toBe(3);
    expect(query.page_size).toBe(50);
    expect(query.search).toBe("judi");
  });

  it("ignores unknown sort fields, bad pages and unknown statuses", () => {
    const query = parseQuery(new URLSearchParams("sort=password&order=sideways&page=-4&page_size=9999&internal_status=Hacked"));
    expect(query.sort).toBe(DEFAULT_QUERY.sort);
    expect(query.order).toBe(DEFAULT_QUERY.order);
    expect(query.page).toBe(1);
    expect(query.page_size).toBe(DEFAULT_QUERY.page_size);
    expect(query.internal_status).toEqual([]);
  });
});

describe("toSearchParams", () => {
  it("omits defaults so URLs stay short", () => {
    expect(toSearchParams(DEFAULT_QUERY).toString()).toBe("");
  });

  it("round-trips through parseQuery", () => {
    const query = { ...DEFAULT_QUERY, search: "toko", category: ["Gambling"], researcher: [""], page: 2, order: "asc" as const };
    expect(parseQuery(toSearchParams(query))).toEqual(query);
  });
});

describe("toApiParams", () => {
  it("always includes paging and sorting", () => {
    const params = toApiParams(DEFAULT_QUERY);
    expect(params.get("page")).toBe("1");
    expect(params.get("page_size")).toBe("25");
    expect(params.get("sort")).toBe("created_at");
    expect(params.get("order")).toBe("desc");
    expect(params.has("search")).toBe(false);
  });
});

describe("activeFilterCount", () => {
  it("counts filter groups, search and the duplicates flag", () => {
    expect(activeFilterCount(DEFAULT_QUERY)).toBe(0);
    expect(activeFilterCount({ ...DEFAULT_QUERY, search: "x", category: ["A", "B"], duplicates_only: true })).toBe(3);
  });
});
