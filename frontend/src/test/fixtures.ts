import type {
  Box,
  ChatMessage,
  DocumentState,
  DocumentSummary,
  LibraryAnswer,
  Licence,
  LicenceField,
} from "../api/types";

export const DOC_ID = "a".repeat(32);

export const box = (y: number, x0 = 0.1, x1 = 0.5): Box => ({ x0, y0: y, x1, y1: y + 0.04 });

export function field(value: string | null, over: Partial<LicenceField> = {}): LicenceField {
  return {
    value,
    raw: value,
    boxes: value ? [box(0.1)] : [],
    box_source: value ? "ocr" : "none",
    status: value ? "verified" : "missing",
    confidence: value ? 1 : null,
    page: 1,
    ...over,
  };
}

export function sampleLicence(over: Partial<Licence> = {}): Licence {
  return {
    full_name: field("ROHAN ANIL DESHMUKH", { boxes: [box(0.3)] }),
    guardian_name: field("ANIL VASANT DESHMUKH"),
    licence_number: field("MH12 20190001234", { boxes: [box(0.1)] }),
    date_of_birth: field("1990-08-12", { raw: "12-08-1990" }),
    date_of_issue: field("2019-06-16", { raw: "16-06-2019" }),
    date_of_expiry: field("2034-06-15", { raw: "15-06-2034" }),
    address: field("Flat No. 302, Sai Residency, Plot No. 12, Karve Nagar, Pune - 411052", {
      boxes: [box(0.5), box(0.55), box(0.6)],
    }),
    issuing_authority: field("RTO, Pune"),
    blood_group: field("O+"),
    restrictions: field("None"),
    vehicle_classes: [
      {
        code: field("LMV"),
        issue_date: field("2019-06-16"),
        valid_till: field("2034-06-15"),
        note: null,
      },
      {
        code: field("MCWG"),
        issue_date: field("2019-06-16"),
        valid_till: field("2034-06-15"),
        note: null,
      },
    ],
    other_fields: [{ label: "Validity type", field: field("NT") }],
    date_order: "DMY",
    ...over,
  };
}

export function sampleState(over: Partial<DocumentState> = {}): DocumentState {
  return {
    outcome: "extracted",
    document: {
      id: DOC_ID,
      width: 788,
      height: 830,
      created_at: "2026-12-05T10:00:00Z",
      saved: false,
      parent_id: null,
      image_url: `/api/documents/${DOC_ID}/image`,
    },
    extraction: {
      licence: sampleLicence(),
      issues: [],
      model: "gemini-test",
      prompt_version: "extraction-v1",
      ocr_available: true,
      escalated: false,
    },
    candidates: null,
    notice: null,
    saved_values: null,
    saved_at: null,
    ...over,
  };
}

export function pickerState(parentId = "b".repeat(32)): DocumentState {
  return {
    outcome: "multiple_licences",
    document: {
      id: parentId,
      width: 1536,
      height: 1024,
      created_at: "2026-12-05T10:00:00Z",
      saved: false,
      parent_id: null,
      image_url: `/api/documents/${parentId}/image`,
    },
    extraction: null,
    candidates: [
      { x0: 0.01, y0: 0.03, x1: 0.51, y1: 0.83 },
      { x0: 0.53, y0: 0.02, x1: 0.99, y1: 0.83 },
    ],
    notice: null,
    saved_values: null,
    saved_at: null,
  };
}

export function message(over: Partial<ChatMessage>): ChatMessage {
  return {
    id: 1,
    role: "assistant",
    content: "",
    found: null,
    citations: [],
    created_at: "2026-12-05T10:01:00Z",
    ...over,
  };
}

export function summary(over: Partial<DocumentSummary> = {}): DocumentSummary {
  const id = over.id ?? DOC_ID;
  return {
    id,
    created_at: "2026-12-05T10:00:00Z",
    saved: false,
    kind: "extracted",
    full_name: "ROHAN ANIL DESHMUKH",
    licence_number: "MH12 20190001234",
    date_of_expiry: "2034-06-15",
    expires_at: "2026-12-06T10:00:00Z",
    parent_id: null,
    image_url: `/api/documents/${id}/image`,
    ...over,
  };
}

/** An ISO date (YYYY-MM-DD) this many days from today, in the viewer's calendar. */
export function daysFromNow(days: number): string {
  const d = new Date();
  d.setDate(d.getDate() + days);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

export function libraryAnswer(over: Partial<LibraryAnswer> = {}): LibraryAnswer {
  return {
    answer: "BILAL KHAN (MH12 20190000002) holds HMV.",
    found: true,
    grounded: true,
    citations: [
      {
        ref: "R1",
        document_id: "b".repeat(32),
        holder: "BILAL KHAN",
        licence_number: "MH12 20190000002",
        date_of_expiry: "2031-07-09",
      },
    ],
    retrieval: {
      total: 3,
      matching: 3,
      shown: 3,
      complete: true,
      semantic: true,
      filters: [],
      retrieved: [
        {
          ref: "R1",
          document_id: "b".repeat(32),
          holder: "BILAL KHAN",
          licence_number: "MH12 20190000002",
          date_of_expiry: "2031-07-09",
          rank: 1,
          similarity: 0.83,
          matched_by: "both",
        },
        {
          ref: "R2",
          document_id: "c".repeat(32),
          holder: "CHEN WEI",
          licence_number: "DL04 20200000003",
          date_of_expiry: "2034-01-01",
          rank: 2,
          similarity: 0.41,
          matched_by: "none",
        },
      ],
    },
    ...over,
  };
}
