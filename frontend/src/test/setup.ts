import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterAll, afterEach, beforeAll } from "vitest";

import { server } from "./server";

// Node's fetch needs absolute URLs; the app uses relative ones (/api/...).
const realFetch = globalThis.fetch;
globalThis.fetch = ((input: RequestInfo | URL, init?: RequestInit) =>
  realFetch(
    typeof input === "string" && input.startsWith("/") ? `${window.location.origin}${input}` : input,
    init,
  )) as typeof fetch;

beforeAll(() => server.listen({ onUnhandledFrame: "error" }));
afterEach(() => {
  cleanup();
  server.resetHandlers();
  window.history.pushState({}, "", "/");
  document.documentElement.classList.remove("dark");
  localStorage.clear();
});
afterAll(() => server.close());
