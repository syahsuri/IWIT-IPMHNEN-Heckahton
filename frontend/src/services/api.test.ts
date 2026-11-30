import { mockFetch, reply } from "@/test/fixtures";

import { ApiError, api, request, setActor } from "./api";

afterEach(() => setActor(""));

describe("request", () => {
  it("sends the acting team member as X-Actor", async () => {
    const { calls } = mockFetch({ "GET /api/health": { status: "ok" } });
    setActor("Ani");
    await request("/health");
    expect(new Headers(calls[0].init?.headers).get("X-Actor")).toBe("Ani");
  });

  it("omits X-Actor when nobody is selected", async () => {
    const { calls } = mockFetch({ "GET /api/health": { status: "ok" } });
    await request("/health");
    expect(new Headers(calls[0].init?.headers).has("X-Actor")).toBe(false);
  });

  it("sends JSON bodies with a content type", async () => {
    const { calls } = mockFetch({ "POST /api/urls/check": { valid: true } });
    await request("/urls/check", { method: "POST", json: { url: "a.id" } });
    expect(new Headers(calls[0].init?.headers).get("Content-Type")).toBe("application/json");
    expect(calls[0].init?.body).toBe(JSON.stringify({ url: "a.id" }));
  });

  it("turns error bodies into ApiError with code and details", async () => {
    mockFetch({
      "POST /api/candidates": reply(409, {
        detail: "Already recorded",
        code: "internal_duplicate",
        matches: [{ id: "CAN-000001" }],
      }),
    });
    const error = (await request("/candidates", { method: "POST", json: {} }).catch((e) => e)) as ApiError;
    expect(error).toBeInstanceOf(ApiError);
    expect(error.status).toBe(409);
    expect(error.code).toBe("internal_duplicate");
    expect(error.message).toBe("Already recorded");
    expect(error.body.matches).toEqual([{ id: "CAN-000001" }]);
  });

  it("reports network failures as ApiError with status 0", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
    const error = (await request("/health").catch((e) => e)) as ApiError;
    expect(error).toBeInstanceOf(ApiError);
    expect(error.status).toBe(0);
    expect(error.code).toBe("network_error");
  });

  it("returns undefined for 204 responses", async () => {
    mockFetch({ "DELETE /api/team/MEM-000001": reply(204) });
    await expect(request("/team/MEM-000001", { method: "DELETE" })).resolves.toBeUndefined();
  });
});

describe("api.urls.check", () => {
  it("posts the URL", async () => {
    const { calls } = mockFetch({ "POST /api/urls/check": { valid: true, normalized: "a.id" } });
    const result = await api.urls.check("https://www.A.id/");
    expect(result.normalized).toBe("a.id");
    expect(calls[0].init?.body).toBe(JSON.stringify({ url: "https://www.A.id/" }));
  });
});
