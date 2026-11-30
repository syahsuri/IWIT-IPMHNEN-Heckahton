import { fromLocalInput, nowLocalInput, toLocalInput } from "./datetime";

describe("datetime-local helpers", () => {
  it("round-trips an instant through the input format with seconds", () => {
    const iso = "2026-11-30T03:15:42.000Z";
    const local = toLocalInput(iso);
    expect(local).toMatch(/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}$/);
    expect(fromLocalInput(local)).toBe(iso);
  });

  it("treats empty values as missing", () => {
    expect(toLocalInput(null)).toBe("");
    expect(fromLocalInput("")).toBeNull();
  });

  it("accepts minute-precision input (browsers omit :00 seconds)", () => {
    const local = toLocalInput("2026-11-30T03:15:00.000Z").slice(0, 16);
    expect(fromLocalInput(local)).toBe("2026-11-30T03:15:00.000Z");
  });

  it("formats the current time to the second", () => {
    expect(nowLocalInput()).toMatch(/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}$/);
  });
});
