import type {
  ChatAnswer,
  ChatMessage,
  DocumentState,
  DocumentSummary,
  Issue,
  LibraryAnswer,
  LicenceValues,
  SaveResponse,
} from "./types";

/** A failure returned by the API (or a network failure), with a message safe to show users. */
export class ApiError extends Error {
  constructor(
    public readonly code: string,
    message: string,
    public readonly status: number,
    public readonly details: Issue[] = [],
    /** For DUPLICATE_* errors: the licence that is already in the list. */
    public readonly existingId?: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, { credentials: "same-origin", ...init });
  } catch {
    throw new ApiError("NETWORK", "Can't reach the server. Check your connection and try again.", 0);
  }
  if (response.status === 204) return undefined as T;

  const body = await response.json().catch(() => null);
  if (!response.ok) {
    const error = body?.error;
    throw new ApiError(
      error?.code ?? "UNKNOWN",
      error?.message ?? "Something went wrong. Please try again.",
      response.status,
      Array.isArray(error?.details) ? error.details : [],
      typeof error?.existing_id === "string" ? error.existing_id : undefined,
    );
  }
  return body as T;
}

const json = (method: string, data: unknown): RequestInit => ({
  method,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(data),
});

export const api = {
  upload(file: File): Promise<DocumentState> {
    const form = new FormData();
    form.append("file", file);
    return request("/api/documents", { method: "POST", body: form });
  },
  select: (id: string, index: number): Promise<DocumentState> =>
    request(`/api/documents/${id}/select`, json("POST", { index })),
  getDocument: (id: string): Promise<DocumentState> => request(`/api/documents/${id}`),
  deleteDocument: (id: string): Promise<void> =>
    request(`/api/documents/${id}`, { method: "DELETE" }),
  save: (id: string, values: LicenceValues, acknowledgedWarnings: boolean): Promise<SaveResponse> =>
    request(
      `/api/documents/${id}/record`,
      json("PUT", { values, acknowledged_warnings: acknowledgedWarnings }),
    ),
  validate: (values: LicenceValues): Promise<Issue[]> =>
    request("/api/validate", json("POST", values)),
  listDocuments: (): Promise<DocumentSummary[]> => request("/api/documents"),
  chatHistory: (id: string): Promise<ChatMessage[]> => request(`/api/documents/${id}/chat`),
  ask: (id: string, question: string): Promise<ChatAnswer> =>
    request(`/api/documents/${id}/chat`, json("POST", { question })),
  askLibrary: (question: string): Promise<LibraryAnswer> =>
    request("/api/library/ask", json("POST", { question })),
};
