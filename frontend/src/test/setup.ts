import "@testing-library/jest-dom/vitest";
import { configure } from "@testing-library/react";

// Pages are lazy-loaded; with every test file running in parallel the first render of a
// page chunk can take longer than Testing Library's 1 s default.
configure({ asyncUtilTimeout: 5000 });

// jsdom lacks these browser APIs used by Recharts / Radix.
class ResizeObserverStub {
  observe() {}
  unobserve() {}
  disconnect() {}
}
globalThis.ResizeObserver ??= ResizeObserverStub as unknown as typeof ResizeObserver;

if (!window.matchMedia) {
  window.matchMedia = (query: string) =>
    ({
      matches: false,
      media: query,
      onchange: null,
      addListener() {},
      removeListener() {},
      addEventListener() {},
      removeEventListener() {},
      dispatchEvent: () => false,
    }) as MediaQueryList;
}

Element.prototype.scrollIntoView ??= function scrollIntoView() {};
Element.prototype.hasPointerCapture ??= () => false;
Element.prototype.releasePointerCapture ??= () => {};

afterEach(() => {
  localStorage.clear();
  document.documentElement.className = "";
});
