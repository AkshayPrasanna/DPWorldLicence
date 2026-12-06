import { HttpResponse, http } from "msw";
import { setupServer } from "msw/node";

import type { Issue } from "../api/types";

const DATE_FIELDS = ["date_of_birth", "date_of_issue", "date_of_expiry"] as const;
const ISO = /^\d{4}-\d{2}-\d{2}$/;

/** A tiny stand-in for the server's validator: enough to drive the form's behaviour in tests. */
export function fakeValidate(values: Record<string, unknown>): Issue[] {
  const issues: Issue[] = [];
  for (const field of DATE_FIELDS) {
    const v = values[field];
    if (typeof v === "string" && v && !ISO.test(v)) {
      issues.push({
        severity: "error",
        field,
        code: "DATE_UNPARSEABLE",
        message: `'${v}' is not a valid date. Use YYYY-MM-DD.`,
      });
    }
  }
  return issues;
}

export const server = setupServer(
  http.post("*/api/validate", async ({ request }) =>
    HttpResponse.json(fakeValidate((await request.json()) as Record<string, unknown>)),
  ),
  http.get("*/api/documents", () => HttpResponse.json([])),
);

export const apiError = (
  status: number,
  code: string,
  message: string,
  details: unknown[] = [],
  extra: Record<string, unknown> = {},
) => HttpResponse.json({ error: { code, message, details, ...extra } }, { status });
