import { act, renderHook } from "@testing-library/react";

import { applyStoredTheme, useTheme } from "./useTheme";

describe("useTheme", () => {
  it("defaults to light", () => {
    const { result } = renderHook(() => useTheme());
    expect(result.current.theme).toBe("light");
    expect(document.documentElement.classList.contains("dark")).toBe(false);
  });

  it("toggles dark mode and remembers it", () => {
    const { result } = renderHook(() => useTheme());
    act(() => result.current.toggle());
    expect(result.current.theme).toBe("dark");
    expect(document.documentElement.classList.contains("dark")).toBe(true);
    expect(localStorage.getItem("iwit.theme")).toBe("dark");
  });

  it("restores the stored theme before first render", () => {
    localStorage.setItem("iwit.theme", "dark");
    applyStoredTheme();
    expect(document.documentElement.classList.contains("dark")).toBe(true);
  });
});
