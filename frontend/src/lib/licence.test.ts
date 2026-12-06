import { describe, expect, it } from "vitest";

import { expiryInfo } from "./licence";

const TODAY = new Date(2026, 11, 5, 15, 30); // 5 Dec 2026, mid-afternoon: time of day must not matter

describe("expiryInfo", () => {
  it.each([
    ["2034-06-15", "ok", ""],
    ["2027-03-06", "ok", ""], // 91 days
    ["2027-03-05", "soon", "Expires in 90 d"],
    ["2026-12-25", "soon", "Expires in 20 d"],
    ["2026-12-06", "soon", "Expires in 1 d"],
    ["2026-12-05", "soon", "Expires today"],
    ["2026-12-04", "expired", "Expired"],
    ["2020-01-01", "expired", "Expired"],
  ])("%s -> %s", (iso, state, badge) => {
    const info = expiryInfo(iso, TODAY);
    expect(info.state).toBe(state);
    expect(info.badge).toBe(badge);
  });

  it("counts whole days regardless of the time of day", () => {
    expect(expiryInfo("2026-12-06", new Date(2026, 11, 5, 0, 1)).days).toBe(1);
    expect(expiryInfo("2026-12-06", new Date(2026, 11, 5, 23, 59)).days).toBe(1);
  });

  it.each([null, undefined, "", "soon", "15-06-2034", "2034-6-1"])("has nothing to say about %s", (value) => {
    expect(expiryInfo(value as string, TODAY)).toEqual({ state: "none", days: 0, badge: "" });
  });
});
