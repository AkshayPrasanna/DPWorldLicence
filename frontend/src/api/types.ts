// Friendly aliases over the types generated from the backend's OpenAPI spec (`pnpm gen:api`).
// Never hand-write API shapes: regenerate instead, so the UI and the server cannot drift.
import type { components } from "./schema";

type S = components["schemas"];

export type DocumentState = S["DocumentState"];
export type ExtractionOut = S["ExtractionOut"];
export type Licence = S["Licence"];
export type LicenceField = S["Field_"];
export type LicenceValues = S["LicenceValues"];
export type ClassValues = S["ClassValues"];
export type OtherValues = S["OtherValues"];
export type Issue = S["Issue"];
export type Box = S["Box"];
export type Citation = S["Citation"];
export type ChatAnswer = S["ChatAnswer"];
export type ChatMessage = S["ChatMessageOut"];
export type DocumentSummary = S["DocumentSummary"];
export type SaveResponse = S["SaveResponse"];
export type LibraryAnswer = S["LibraryAnswer"];
export type LibraryCitation = S["LibraryCitation"];
export type RetrievedLicence = S["RetrievedLicence"];

/** What the viewer outlines: one or more boxes (an address spans several lines). */
export interface Highlight {
  boxes: Box[];
  label?: string;
}
