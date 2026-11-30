import { ApiError } from "@/services/api";

import { errorMessage, fieldErrors } from "./errors";

function apiError(body: Record<string, unknown>, status = 422) {
  return new ApiError(String(body.detail), status, String(body.code), body as never);
}

describe("fieldErrors", () => {
  it("maps API validation errors by field", () => {
    const error = apiError({
      detail: "Invalid request",
      code: "validation_error",
      errors: [
        { field: "original_url", message: "URLs with an explicit port are not allowed." },
        { field: "changes.researcher", message: "Too long" },
      ],
    });
    expect(fieldErrors(error)).toEqual({
      original_url: "URLs with an explicit port are not allowed.",
      "changes.researcher": "Too long",
    });
  });

  it("returns nothing for other errors", () => {
    expect(fieldErrors(new Error("boom"))).toEqual({});
    expect(fieldErrors(apiError({ detail: "Conflict", code: "internal_duplicate" }, 409))).toEqual({});
  });
});

describe("errorMessage", () => {
  it("prefers the API detail", () => {
    expect(errorMessage(apiError({ detail: "Team is full", code: "team_limit" }, 409))).toBe("Team is full");
    expect(errorMessage(new Error("plain"))).toBe("plain");
    expect(errorMessage("weird")).toBe("Something went wrong.");
  });
});
