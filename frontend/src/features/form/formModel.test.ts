import { describe, expect, it } from "vitest";

import { sampleLicence } from "../../test/fixtures";
import {
  type FormValues,
  formSchema,
  fromLicence,
  fromValues,
  isValidIsoDate,
  sameValue,
  toPayload,
} from "./formModel";

describe("isValidIsoDate", () => {
  it.each(["2019-06-16", "2000-02-29", "1990-08-12"])("accepts %s", (v) => {
    expect(isValidIsoDate(v)).toBe(true);
  });
  it.each(["16-06-2019", "2019-6-16", "2019-13-01", "2019-02-30", "2001-02-29", "", "soon"])(
    "rejects %s",
    (v) => {
      expect(isValidIsoDate(v)).toBe(false);
    },
  );
});

describe("form mapping", () => {
  it("fills the form from the AI reading, with empty strings for missing values", () => {
    const licence = sampleLicence({
      restrictions: { ...sampleLicence().restrictions, value: null, raw: null, status: "missing" },
    });
    const form = fromLicence(licence);

    expect(form.full_name).toBe("ROHAN ANIL DESHMUKH");
    expect(form.date_of_expiry).toBe("2034-06-15");
    expect(form.restrictions).toBe("");
    expect(form.vehicle_classes.map((c) => c.code)).toEqual(["LMV", "MCWG"]);
    expect(form.other_fields).toEqual([{ label: "Validity type", value: "NT" }]);
  });

  it("round-trips through the API payload and back", () => {
    const form = fromLicence(sampleLicence());
    expect(fromValues(toPayload(form))).toEqual(form);
  });

  it("turns blanks into nulls, trims, and drops empty rows", () => {
    const form: FormValues = {
      ...fromLicence(sampleLicence()),
      full_name: "  PRIYA  ",
      blood_group: "   ",
      vehicle_classes: [
        { code: " LMV ", issue_date: "", valid_till: "", note: " NT " },
        { code: "", issue_date: "", valid_till: "", note: "" },
      ],
      other_fields: [
        { label: "  ", value: "orphan" },
        { label: "Form", value: "" },
      ],
    };

    const payload = toPayload(form);

    expect(payload.full_name).toBe("PRIYA");
    expect(payload.blood_group).toBeNull();
    expect(payload.vehicle_classes).toEqual([
      { code: "LMV", issue_date: null, valid_till: null, note: "NT" },
    ]);
    expect(payload.other_fields).toEqual([{ label: "Form", value: null }]);
  });

  it("treats whitespace-only differences as the same value", () => {
    expect(sameValue(" a ", "a")).toBe(true);
    expect(sameValue("a", "b")).toBe(false);
  });
});

describe("formSchema", () => {
  const valid = () => fromLicence(sampleLicence());

  it("accepts the AI reading", () => {
    expect(formSchema.safeParse(valid()).success).toBe(true);
  });

  it("flags a non-ISO date on the right field", () => {
    const result = formSchema.safeParse({ ...valid(), date_of_birth: "12-08-1990" });
    expect(result.success).toBe(false);
    if (!result.success) {
      expect(result.error.issues[0].path).toEqual(["date_of_birth"]);
      expect(result.error.issues[0].message).toBe("Use YYYY-MM-DD");
    }
  });

  it("allows blank dates, rejects blank labels and over-long text", () => {
    expect(formSchema.safeParse({ ...valid(), date_of_issue: "" }).success).toBe(true);
    expect(
      formSchema.safeParse({ ...valid(), other_fields: [{ label: " ", value: "x" }] }).success,
    ).toBe(false);
    expect(formSchema.safeParse({ ...valid(), address: "a".repeat(1001) }).success).toBe(false);
  });
});
