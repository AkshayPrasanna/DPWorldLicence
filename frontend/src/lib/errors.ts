import { ApiError } from "../api/client";

/** A message that is safe to show: the server's own text for API errors, a generic one otherwise. */
export function errorText(error: unknown): string {
  return error instanceof ApiError ? error.message : "Something went wrong. Please try again.";
}
