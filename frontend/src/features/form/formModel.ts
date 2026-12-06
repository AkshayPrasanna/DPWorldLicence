import { z } from "zod";

import type { Licence, LicenceValues } from "../../api/types";

/** The licence-level text fields, in the order the brief lists them. */
export const SCALAR_FIELDS = [
  { name: "full_name", label: "Full name", kind: "text" },
  { name: "licence_number", label: "Driving licence number", kind: "text" },
  { name: "date_of_birth", label: "Date of birth", kind: "date" },
  { name: "date_of_issue", label: "Date of issue", kind: "date" },
  { name: "date_of_expiry", label: "Date of expiry", kind: "date" },
  { name: "address", label: "Address", kind: "textarea" },
  { name: "issuing_authority", label: "Issuing authority", kind: "text" },
  { name: "guardian_name", label: "Son / daughter / wife of", kind: "text" },
  { name: "blood_group", label: "Blood group", kind: "text" },
  { name: "restrictions", label: "Restrictions", kind: "text" },
] as const;

export type ScalarName = (typeof SCALAR_FIELDS)[number]["name"];

export interface ClassRow {
  code: string;
  issue_date: string;
  valid_till: string;
  note: string;
}

export interface OtherRow {
  label: string;
  value: string;
}

/** The form holds plain strings: an empty string means "no value". */
export type FormValues = Record<ScalarName, string> & {
  vehicle_classes: ClassRow[];
  other_fields: OtherRow[];
};

export const MAX_TEXT = 1000;
export const MAX_ROWS = 30;

export function isValidIsoDate(value: string): boolean {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const date = new Date(`${value}T00:00:00Z`);
  return !Number.isNaN(date.getTime()) && date.toISOString().slice(0, 10) === value;
}

const text = z.string().max(MAX_TEXT, `Keep this under ${MAX_TEXT} characters`);
const isoDate = text.refine((v) => v.trim() === "" || isValidIsoDate(v.trim()), "Use YYYY-MM-DD");

/** Instant feedback only. The server re-validates everything on save and is authoritative. */
export const formSchema = z.object({
  full_name: text,
  licence_number: text,
  date_of_birth: isoDate,
  date_of_issue: isoDate,
  date_of_expiry: isoDate,
  address: text,
  issuing_authority: text,
  guardian_name: text,
  blood_group: text,
  restrictions: text,
  vehicle_classes: z
    .array(z.object({ code: text, issue_date: isoDate, valid_till: isoDate, note: text }))
    .max(MAX_ROWS),
  other_fields: z
    .array(
      z.object({
        label: z.string().trim().min(1, "Give this item a label").max(200),
        value: text,
      }),
    )
    .max(MAX_ROWS),
});

const s = (value: string | null | undefined) => value ?? "";

export function fromValues(values: LicenceValues): FormValues {
  const scalars = Object.fromEntries(
    SCALAR_FIELDS.map(({ name }) => [name, s(values[name])]),
  ) as Record<ScalarName, string>;
  return {
    ...scalars,
    vehicle_classes: values.vehicle_classes.map((c) => ({
      code: s(c.code),
      issue_date: s(c.issue_date),
      valid_till: s(c.valid_till),
      note: s(c.note),
    })),
    other_fields: values.other_fields.map((o) => ({ label: o.label, value: s(o.value) })),
  };
}

/** The AI's reading as form values (dates already ISO where the server could parse them). */
export function fromLicence(licence: Licence): FormValues {
  const scalars = Object.fromEntries(
    SCALAR_FIELDS.map(({ name }) => [name, s(licence[name].value)]),
  ) as Record<ScalarName, string>;
  return {
    ...scalars,
    vehicle_classes: licence.vehicle_classes.map((c) => ({
      code: s(c.code.value),
      issue_date: s(c.issue_date.value),
      valid_till: s(c.valid_till.value),
      note: s(c.note),
    })),
    other_fields: licence.other_fields.map((o) => ({ label: o.label, value: s(o.field.value) })),
  };
}

const blank = (value: string) => (value.trim() === "" ? null : value.trim());

/** Form -> API payload: trim, blank -> null, and drop rows the user left empty. */
export function toPayload(values: FormValues): LicenceValues {
  const scalars = Object.fromEntries(
    SCALAR_FIELDS.map(({ name }) => [name, blank(values[name])]),
  ) as Record<ScalarName, string | null>;
  return {
    ...scalars,
    vehicle_classes: values.vehicle_classes
      .map((c) => ({
        code: blank(c.code),
        issue_date: blank(c.issue_date),
        valid_till: blank(c.valid_till),
        note: blank(c.note),
      }))
      .filter((c) => c.code || c.issue_date || c.valid_till || c.note),
    other_fields: values.other_fields
      .filter((o) => o.label.trim() !== "")
      .map((o) => ({ label: o.label.trim(), value: blank(o.value) })),
  };
}

/** Compare ignoring surrounding whitespace, so merely tidying a value is not an "edit". */
export function sameValue(a: string, b: string): boolean {
  return a.trim() === b.trim();
}
