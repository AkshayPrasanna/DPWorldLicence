import { describe, expect, it } from "vitest";

import { formatDateTime, timeAgo, timeLeft } from "./time";

const NOW = Date.parse("2026-12-05T12:00:00Z");
const at = (ms: number) => new Date(NOW + ms).toISOString();
const MIN = 60_000;
const HOUR = 60 * MIN;

describe("timeAgo", () => {
  it.each([
    [-5_000, "just now"],
    [-59 * 1000, "just now"],
    [-5 * MIN, "5 min ago"],
    [-59 * MIN, "59 min ago"],
    [-2 * HOUR, "2 h ago"],
    [-23 * HOUR, "23 h ago"],
    [-3 * 24 * HOUR, "3 d ago"],
  ])("%d ms -> %s", (offset, expected) => {
    expect(timeAgo(at(offset), NOW)).toBe(expected);
  });

  it("never reports the future as negative time", () => {
    expect(timeAgo(at(+10 * MIN), NOW)).toBe("just now");
  });
});

describe("timeLeft", () => {
  it.each([
    [23 * HOUR + 30 * MIN, "23 h left"],
    [HOUR, "1 h left"],
    [45 * MIN, "45 min left"],
    [30_000, "expiring"],
    [-HOUR, "expiring"],
  ])("%d ms -> %s", (offset, expected) => {
    expect(timeLeft(at(offset), NOW)).toBe(expected);
  });
});

describe("formatDateTime", () => {
  it("renders a readable date and time", () => {
    const text = formatDateTime("2026-12-05T10:30:00Z");
    expect(text).toMatch(/2026/);
    expect(text).toMatch(/\d{1,2}:\d{2}/);
  });
});
