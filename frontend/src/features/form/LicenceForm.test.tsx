import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse, http } from "msw";
import { describe, expect, it, vi } from "vitest";

import type { Issue, LicenceValues } from "../../api/types";
import { DOC_ID, field, sampleLicence, sampleState } from "../../test/fixtures";
import { renderWithClient } from "../../test/render";
import { apiError, server } from "../../test/server";
import { LicenceForm } from "./LicenceForm";

const EXPIRED: Issue = {
  severity: "warning",
  field: "date_of_expiry",
  code: "LICENCE_EXPIRED",
  message: "This licence expired on 2020-01-01.",
};

function setup(opts: { licence?: ReturnType<typeof sampleLicence>; saved?: LicenceValues | null } = {}) {
  const onHighlight = vi.fn();
  const state = sampleState();
  const extraction = { ...state.extraction!, licence: opts.licence ?? state.extraction!.licence };
  renderWithClient(
    <LicenceForm
      documentId={DOC_ID}
      extraction={extraction}
      savedValues={opts.saved}
      onHighlight={onHighlight}
    />,
  );
  return { onHighlight, user: userEvent.setup() };
}

const saveButton = () => screen.getByRole("button", { name: /^save/i });
const ready = () => waitFor(() => expect(saveButton()).toBeEnabled(), { timeout: 3000 });

describe("LicenceForm: reviewing the extraction", () => {
  it("pre-fills every field from the AI reading, in the order the brief lists them", async () => {
    setup();

    expect(screen.getByLabelText("Full name")).toHaveValue("ROHAN ANIL DESHMUKH");
    expect(screen.getByLabelText("Driving licence number")).toHaveValue("MH12 20190001234");
    expect(screen.getByLabelText("Date of birth")).toHaveValue("1990-08-12");
    expect(screen.getByLabelText("Date of issue")).toHaveValue("2019-06-16");
    expect(screen.getByLabelText("Date of expiry")).toHaveValue("2034-06-15");
    expect(screen.getByLabelText("Address")).toHaveValue(
      "Flat No. 302, Sai Residency, Plot No. 12, Karve Nagar, Pune - 411052",
    );
    expect(screen.getByLabelText("Issuing authority")).toHaveValue("RTO, Pune");
    expect(screen.getByLabelText("Blood group")).toHaveValue("O+");
    expect(screen.getAllByLabelText("Class").map((i) => (i as HTMLInputElement).value)).toEqual([
      "LMV",
      "MCWG",
    ]);
    expect(screen.getByLabelText("Label")).toHaveValue("Validity type");
    await ready();
  });

  it("shows how far each value can be trusted", async () => {
    setup({
      licence: sampleLicence({
        blood_group: field("O+", { status: "unverified" }),
        full_name: field("ROHAN", { status: "partial" }),
        restrictions: field(null),
      }),
    });

    // The field wrapper holds the label row (with the badge) and the input.
    const badgeOf = (label: string) => within(screen.getByLabelText(label).closest("div")!);
    expect(badgeOf("Blood group").getByText("Not confirmed")).toBeInTheDocument();
    expect(badgeOf("Full name").getByText(/^Partly matched/)).toBeInTheDocument();
    expect(badgeOf("Restrictions").getByText("Not found")).toBeInTheDocument();
    // A verified value shows where it was found, and says what confirmed it on hover.
    const verified = badgeOf("Issuing authority").getByText("Verified · p.1");
    expect(verified).toHaveAttribute("title", "Confirmed by OCR on the document");
    await ready();
  });

  it("marks an edited field and lets the user reset it to the AI reading", async () => {
    const { user } = setup();
    const name = screen.getByLabelText("Full name");

    await user.clear(name);
    await user.type(name, "ROHAN A DESHMUKH");

    expect(await screen.findByText("Edited")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Reset to the AI reading" }));
    expect(name).toHaveValue("ROHAN ANIL DESHMUKH");
    expect(screen.queryByText("Edited")).not.toBeInTheDocument();
  });

  it("outlines the source on the document when a field is focused or hovered", async () => {
    const { onHighlight, user } = setup();

    await user.click(screen.getByLabelText("Full name"));
    expect(onHighlight).toHaveBeenLastCalledWith({
      boxes: sampleLicence().full_name.boxes,
      label: "Full name",
    });

    await user.click(document.body); // pointer leaves and focus is lost
    expect(onHighlight).toHaveBeenLastCalledWith(null);

    await user.hover(screen.getByLabelText("Address"));
    expect(onHighlight.mock.lastCall?.[0].boxes).toHaveLength(3); // one box per address line
    await ready();
  });

  it("does not try to highlight a field that was not found", async () => {
    const { onHighlight, user } = setup({ licence: sampleLicence({ restrictions: field(null) }) });
    await user.click(screen.getByLabelText("Restrictions"));
    expect(onHighlight).not.toHaveBeenCalledWith(expect.objectContaining({ label: "Restrictions" }));
    await ready();
  });

  it("restores the user's saved values when the document is reopened", async () => {
    const saved: LicenceValues = {
      full_name: "CORRECTED NAME",
      vehicle_classes: [{ code: "LMV" }],
      other_fields: [],
    };
    setup({ saved });

    expect(screen.getByLabelText("Full name")).toHaveValue("CORRECTED NAME");
    expect(screen.getAllByLabelText("Class")).toHaveLength(1);
    // Fields the user changed relative to the AI reading are flagged as edited.
    expect((await screen.findAllByText("Edited")).length).toBeGreaterThan(0);
  });
});

describe("LicenceForm: validation", () => {
  it("blocks saving a malformed date, with the message next to the field", async () => {
    const { user } = setup();
    await ready();

    const dob = screen.getByLabelText("Date of birth");
    await user.clear(dob);
    await user.type(dob, "12-08-1990");

    expect(await screen.findByText("Use YYYY-MM-DD")).toBeInTheDocument();
    expect(dob).toHaveAttribute("aria-invalid", "true");
    expect(saveButton()).toBeDisabled();

    await user.clear(dob);
    await user.type(dob, "1990-08-12");
    await ready();
    expect(screen.queryByText("Use YYYY-MM-DD")).not.toBeInTheDocument();
  });

  it("shows the server's blocking errors and keeps Save disabled", async () => {
    server.use(
      http.post("*/api/validate", () =>
        HttpResponse.json([
          {
            severity: "error",
            field: "date_of_expiry",
            code: "EXPIRY_BEFORE_ISSUE",
            message: "Expiry date is before the issue date.",
          },
        ]),
      ),
    );
    setup();

    expect(await screen.findByRole("alert")).toHaveTextContent("Expiry date is before the issue date.");
    expect(saveButton()).toBeDisabled();
  });

  it("requires warnings to be acknowledged before saving", async () => {
    server.use(http.post("*/api/validate", () => HttpResponse.json([EXPIRED])));
    const { user } = setup();

    expect(await screen.findByText("Please review before saving")).toBeInTheDocument();
    expect(saveButton()).toBeDisabled();

    await user.click(screen.getByRole("checkbox", { name: /reviewed these/i }));
    await ready();
  });

  it("asks again if a different warning appears after acknowledging", async () => {
    let issues: Issue[] = [EXPIRED];
    server.use(http.post("*/api/validate", () => HttpResponse.json(issues)));
    const { user } = setup();
    await user.click(await screen.findByRole("checkbox", { name: /reviewed these/i }));
    await ready();

    issues = [
      EXPIRED,
      { severity: "warning", field: "licence_number", code: "LICENCE_NUMBER_FORMAT", message: "Odd number." },
    ];
    const number = screen.getByLabelText("Driving licence number");
    await user.clear(number);
    await user.type(number, "X1");

    await waitFor(() => expect(screen.getByText("Odd number.", { selector: "li" })).toBeInTheDocument(), {
      timeout: 3000,
    });
    expect(screen.getByRole("checkbox", { name: /reviewed these/i })).not.toBeChecked();
    expect(saveButton()).toBeDisabled();
  });
});

describe("LicenceForm: saving", () => {
  it("sends the edited values, with blanks as null, and reports what changed", async () => {
    let body: { values: LicenceValues; acknowledged_warnings: boolean } | null = null;
    server.use(
      http.put(`*/api/documents/${DOC_ID}/record`, async ({ request }) => {
        body = (await request.json()) as typeof body;
        return HttpResponse.json({
          saved_at: "2026-12-05T10:05:00Z",
          changed_fields: ["full_name"],
          issues: [],
        });
      }),
    );
    const { user } = setup();
    await ready();

    const name = screen.getByLabelText("Full name");
    await user.clear(name);
    await user.type(name, "ROHAN A DESHMUKH");
    await user.clear(screen.getByLabelText("Restrictions"));
    await ready();
    await user.click(saveButton());

    expect(await screen.findByRole("status")).toHaveTextContent("You changed 1 field from the AI reading");
    expect(body!.values.full_name).toBe("ROHAN A DESHMUKH");
    expect(body!.values.restrictions).toBeNull();
    expect(body!.values.date_of_expiry).toBe("2034-06-15");
    expect(body!.values.vehicle_classes?.map((c) => c.code)).toEqual(["LMV", "MCWG"]);
    expect(body!.acknowledged_warnings).toBe(false);
  });

  it("tells the server the warnings were acknowledged", async () => {
    server.use(http.post("*/api/validate", () => HttpResponse.json([EXPIRED])));
    let acknowledged: boolean | null = null;
    server.use(
      http.put(`*/api/documents/${DOC_ID}/record`, async ({ request }) => {
        acknowledged = ((await request.json()) as { acknowledged_warnings: boolean }).acknowledged_warnings;
        return HttpResponse.json({ saved_at: "2026-12-05T10:05:00Z", changed_fields: [], issues: [EXPIRED] });
      }),
    );
    const { user } = setup();
    await user.click(await screen.findByRole("checkbox", { name: /reviewed these/i }));
    await ready();

    await user.click(saveButton());

    expect(await screen.findByText(/Nothing was changed/)).toBeInTheDocument();
    expect(acknowledged).toBe(true);
  });

  it("shows a save failure and stays editable", async () => {
    server.use(
      http.put(`*/api/documents/${DOC_ID}/record`, () =>
        apiError(404, "NOT_FOUND", "Document not found."),
      ),
    );
    const { user } = setup();
    await ready();

    await user.click(saveButton());

    expect(await screen.findByRole("alert")).toHaveTextContent("Document not found.");
    expect(screen.getByLabelText("Full name")).toBeEnabled();
  });

  it("clears the saved message as soon as the user edits again", async () => {
    server.use(
      http.put(`*/api/documents/${DOC_ID}/record`, () =>
        HttpResponse.json({ saved_at: "2026-12-05T10:05:00Z", changed_fields: [], issues: [] }),
      ),
    );
    const { user } = setup();
    await ready();
    await user.click(saveButton());
    expect(await screen.findByRole("status")).toBeInTheDocument();

    await user.type(screen.getByLabelText("Full name"), "X");

    await waitFor(() => expect(screen.queryByRole("status")).not.toBeInTheDocument());
  });
});

describe("LicenceForm: rows", () => {
  it("adds and removes vehicle classes and other details", async () => {
    const { user } = setup();
    await ready();

    await user.click(screen.getByRole("button", { name: "+ Add class" }));
    expect(screen.getAllByLabelText("Class")).toHaveLength(3);
    await user.click(screen.getByRole("button", { name: "Remove class 3" }));
    await user.click(screen.getByRole("button", { name: "Remove class 1" }));
    expect(screen.getAllByLabelText("Class").map((i) => (i as HTMLInputElement).value)).toEqual(["MCWG"]);

    await user.click(screen.getByRole("button", { name: "+ Add other detail" }));
    expect(screen.getAllByLabelText("Label")).toHaveLength(2);
  });

  it("requires a label for an added detail", async () => {
    const { user } = setup();
    await user.click(screen.getByRole("button", { name: "+ Add other detail" }));
    await user.type(screen.getAllByLabelText("Value")[1], "something");

    expect(await screen.findByText("Give this item a label")).toBeInTheDocument();
    expect(saveButton()).toBeDisabled();
  });

  it("says when no class was found", async () => {
    setup({ licence: sampleLicence({ vehicle_classes: [] }) });
    expect(screen.getByText("No vehicle class was found.")).toBeInTheDocument();
    await ready();
  });
});


describe("LicenceForm: OCR notice", () => {
  const render = (over: { model: string; ocr_available: boolean }) => {
    const state = sampleState();
    renderWithClient(
      <LicenceForm
        documentId={DOC_ID}
        extraction={{ ...state.extraction!, ...over }}
        onHighlight={vi.fn()}
      />,
    );
  };

  it("warns when the model read the card but OCR could not cross-check it", () => {
    render({ model: "gemini-test", ocr_available: false });
    expect(screen.getByText(/Text recognition was unavailable/)).toBeInTheDocument();
  });

  it("does not blame OCR on a manual-entry form where no reading was attempted", () => {
    render({ model: "none", ocr_available: false });
    expect(screen.queryByText(/Text recognition was unavailable/)).not.toBeInTheDocument();
  });
});
