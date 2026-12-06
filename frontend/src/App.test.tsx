import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse, http } from "msw";
import { describe, expect, it } from "vitest";

import App from "./App";
import type { DocumentSummary } from "./api/types";
import {
  DOC_ID,
  field,
  pickerState,
  sampleLicence,
  sampleState,
  summary,
} from "./test/fixtures";
import { renderWithClient } from "./test/render";
import { apiError, server } from "./test/server";

const PARENT_ID = "b".repeat(32);
const CHILD_ID = "c".repeat(32);
const OTHER_ID = "d".repeat(32);

const png = () => new File([new Uint8Array(500)], "licence.png", { type: "image/png" });

function go(path: string) {
  window.history.pushState({}, "", path);
}

function mockDocuments(states: Record<string, unknown>) {
  server.use(
    http.get("*/api/documents/:id", ({ params }) => {
      const state = states[params.id as string];
      return state ? HttpResponse.json(state) : apiError(404, "NOT_FOUND", "Document not found.");
    }),
    http.get("*/api/documents/:id/chat", () => HttpResponse.json([])),
  );
}

/** A list the server "remembers": deletes remove rows. */
function mockList(initial: DocumentSummary[]) {
  const state = { rows: [...initial], deleted: [] as string[] };
  server.use(
    http.get("*/api/documents", () => HttpResponse.json(state.rows)),
    http.delete("*/api/documents/:id", ({ params }) => {
      state.deleted.push(params.id as string);
      state.rows = state.rows.filter((r) => r.id !== params.id);
      return new HttpResponse(null, { status: 204 });
    }),
  );
  return state;
}

const upload = async (user: ReturnType<typeof userEvent.setup>) =>
  user.upload(await screen.findByLabelText(/drop a driving licence/i), png());

const breadcrumbHome = () =>
  within(screen.getByRole("navigation", { name: "Breadcrumb" })).getByRole("link", { name: /Licences/ });

describe("navigation", () => {
  it("opens a licence from the list, and the breadcrumb leads back to it", async () => {
    mockList([summary()]);
    mockDocuments({ [DOC_ID]: sampleState() });
    go("/");
    renderWithClient(<App />);
    const user = userEvent.setup();

    await user.click(await screen.findByRole("link", { name: "ROHAN ANIL DESHMUKH" }));
    expect(await screen.findByLabelText("Full name")).toHaveValue("ROHAN ANIL DESHMUKH");
    expect(window.location.pathname).toBe(`/licences/${DOC_ID}`);

    await user.click(breadcrumbHome());

    expect(await screen.findByRole("heading", { name: "Licences" })).toBeInTheDocument();
    expect(window.location.pathname).toBe("/");
  });

  it("the logo and the sidebar lead home from a licence page", async () => {
    mockList([summary()]);
    mockDocuments({ [DOC_ID]: sampleState() });
    go(`/licences/${DOC_ID}`);
    renderWithClient(<App />);
    const user = userEvent.setup();

    await screen.findByLabelText("Full name");
    await user.click(screen.getAllByRole("link", { name: "Licence reader, home" })[0]);
    expect(await screen.findByRole("heading", { name: "Licences" })).toBeInTheDocument();
  });

  it("the browser's back button returns to the list", async () => {
    mockList([summary()]);
    mockDocuments({ [DOC_ID]: sampleState() });
    go("/");
    renderWithClient(<App />);
    const user = userEvent.setup();

    await user.click(await screen.findByRole("link", { name: "ROHAN ANIL DESHMUKH" }));
    await screen.findByLabelText("Full name");
    await act(async () => {
      window.history.back();
      await new Promise((resolve) => setTimeout(resolve, 20));
    });

    expect(await screen.findByRole("heading", { name: "Licences" })).toBeInTheDocument();
  });

  it("says so for an address that leads nowhere, with a way out", async () => {
    go("/nowhere");
    renderWithClient(<App />);
    expect(await screen.findByRole("heading", { name: "Page not found" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("link", { name: "Back to all licences" }));
    expect(await screen.findByRole("heading", { name: "Licences" })).toBeInTheDocument();
  });

  it("still opens links from the first version of the UI", async () => {
    mockDocuments({ [DOC_ID]: sampleState() });
    go(`/?doc=${DOC_ID}`);
    renderWithClient(<App />);
    expect(await screen.findByLabelText("Full name")).toBeInTheDocument();
    expect(window.location.pathname).toBe(`/licences/${DOC_ID}`);
  });

  it("explains a licence that has expired or been deleted, with a way back", async () => {
    mockDocuments({});
    go(`/licences/${DOC_ID}`);
    renderWithClient(<App />);

    expect(await screen.findByRole("alert")).toHaveTextContent(/no longer available/i);
    await userEvent.click(screen.getByRole("link", { name: "Back to all licences" }));
    expect(await screen.findByRole("heading", { name: "Licences" })).toBeInTheDocument();
  });
});

describe("uploading", () => {
  it("reads the licence and opens it beside the pre-filled form", async () => {
    mockDocuments({ [DOC_ID]: sampleState() });
    server.use(http.post("*/api/documents", () => HttpResponse.json(sampleState())));
    go("/upload");
    renderWithClient(<App />);

    await upload(userEvent.setup());

    expect(await screen.findByLabelText("Full name")).toHaveValue("ROHAN ANIL DESHMUKH");
    expect(screen.getByAltText("Uploaded driving licence")).toHaveAttribute("src", `/api/documents/${DOC_ID}/image`);
    expect(window.location.pathname).toBe(`/licences/${DOC_ID}`);
  });

  it("a new upload shows up in the sidebar count and the list", async () => {
    const list = mockList([]);
    mockDocuments({ [DOC_ID]: sampleState() });
    server.use(
      http.post("*/api/documents", () => {
        list.rows = [summary()];
        return HttpResponse.json(sampleState());
      }),
    );
    go("/upload");
    renderWithClient(<App />);

    await upload(userEvent.setup());
    await screen.findByLabelText("Full name");

    const nav = within(screen.getByRole("navigation", { name: "Primary" }));
    await waitFor(() => expect(nav.getByRole("link", { name: /^Licences/ })).toHaveTextContent("1"));
  });

  it.each([
    ["a rejected upload", () => apiError(415, "UNSUPPORTED_TYPE", "Only JPEG and PNG images are supported."), /JPEG and PNG/],
    ["a non-licence", () => apiError(422, "NOT_A_LICENCE", "This does not look like a driving licence."), /does not look like a driving licence/],
    ["an unreachable server", () => HttpResponse.error(), /can't reach the server/i],
  ])("explains %s and stays on the upload page", async (_label, response, message) => {
    server.use(http.post("*/api/documents", response));
    go("/upload");
    renderWithClient(<App />);

    await upload(userEvent.setup());

    expect(await screen.findByRole("alert")).toHaveTextContent(message);
    expect(window.location.pathname).toBe("/upload");
    expect(screen.getByLabelText(/drop a driving licence/i)).toBeInTheDocument();
  });

  it("opens a blank form, with an explanation, when automatic reading was unavailable", async () => {
    const blank = sampleState({
      outcome: "manual_entry",
      notice: "The AI service is busy. You can fill in the form manually.",
      extraction: {
        ...sampleState().extraction!,
        model: "none",
        ocr_available: false,
        licence: sampleLicence({ full_name: field(null) }),
      },
    });
    mockDocuments({ [DOC_ID]: blank });
    server.use(http.post("*/api/documents", () => HttpResponse.json(blank)));
    go("/upload");
    renderWithClient(<App />);

    await upload(userEvent.setup());

    expect(await screen.findByText(/You can fill in the form manually/)).toBeInTheDocument();
    expect(screen.getByLabelText("Full name")).toHaveValue("");
    expect(screen.queryByText(/Text recognition was unavailable/)).not.toBeInTheDocument();
  });

  it.each([
    ["the same image", "DUPLICATE_IMAGE", "You have already uploaded this image."],
    ["the same licence", "DUPLICATE_LICENCE", "A licence with number MH12 20190001234 is already in your list."],
  ])("refuses %s and offers to open the existing one", async (_label, code, message) => {
    mockList([summary({ id: OTHER_ID })]);
    mockDocuments({ [OTHER_ID]: sampleState({ document: { ...sampleState().document, id: OTHER_ID } }) });
    server.use(
      http.post("*/api/documents", () => apiError(409, code, message, [], { existing_id: OTHER_ID })),
    );
    go("/upload");
    renderWithClient(<App />);
    const user = userEvent.setup();

    await upload(user);

    const notice = await screen.findByRole("alert");
    expect(notice).toHaveTextContent(message);
    expect(window.location.pathname).toBe("/upload"); // nothing new was created

    await user.click(within(notice).getByRole("button", { name: "Open the existing licence" }));

    expect(await screen.findByLabelText("Full name")).toBeInTheDocument();
    expect(window.location.pathname).toBe(`/licences/${OTHER_ID}`);
  });
});

describe("several licences in one image", () => {
  const child = sampleState({
    document: { ...sampleState().document, id: CHILD_ID, parent_id: PARENT_ID, image_url: `/api/documents/${CHILD_ID}/image` },
  });

  it("asks the user to pick one, then reads the chosen licence", async () => {
    mockDocuments({ [PARENT_ID]: pickerState(PARENT_ID), [CHILD_ID]: child });
    let chosen: number | null = null;
    server.use(
      http.post("*/api/documents", () => HttpResponse.json(pickerState(PARENT_ID))),
      http.post(`*/api/documents/${PARENT_ID}/select`, async ({ request }) => {
        chosen = ((await request.json()) as { index: number }).index;
        return HttpResponse.json(child);
      }),
    );
    go("/upload");
    renderWithClient(<App />);
    const user = userEvent.setup();

    await upload(user);
    expect(await screen.findByText(/We found 2 licences/)).toBeInTheDocument();
    expect(window.location.pathname).toBe(`/licences/${PARENT_ID}`);
    expect(screen.queryByLabelText("Full name")).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Select licence 2" }));

    expect(await screen.findByLabelText("Full name")).toHaveValue("ROHAN ANIL DESHMUKH");
    expect(chosen).toBe(1);
    expect(window.location.pathname).toBe(`/licences/${CHILD_ID}`);
  });

  it("lets the user go back and choose the other licence", async () => {
    mockDocuments({ [PARENT_ID]: pickerState(PARENT_ID), [CHILD_ID]: child });
    go(`/licences/${CHILD_ID}`);
    renderWithClient(<App />);

    await userEvent.click(await screen.findByRole("link", { name: /Choose a different licence/ }));

    expect(await screen.findByText(/We found 2 licences/)).toBeInTheDocument();
    expect(window.location.pathname).toBe(`/licences/${PARENT_ID}`);
  });

  it("explains a failed pick and lets the user try again", async () => {
    mockDocuments({ [PARENT_ID]: pickerState(PARENT_ID) });
    server.use(
      http.post(`*/api/documents/${PARENT_ID}/select`, () => apiError(422, "NOT_A_LICENCE", "This does not look like a driving licence.")),
    );
    go(`/licences/${PARENT_ID}`);
    renderWithClient(<App />);

    await userEvent.click(await screen.findByRole("button", { name: "Select licence 1" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("does not look like a driving licence");
    expect(screen.getByRole("button", { name: "Select licence 1" })).toBeEnabled();
  });

  it("opens the licence that is already in the list instead of making a copy", async () => {
    mockDocuments({
      [PARENT_ID]: pickerState(PARENT_ID),
      [OTHER_ID]: sampleState({ document: { ...sampleState().document, id: OTHER_ID } }),
    });
    server.use(
      http.post(`*/api/documents/${PARENT_ID}/select`, () =>
        apiError(409, "DUPLICATE_LICENCE", "A licence with number MH12 20190001234 is already in your list.", [], { existing_id: OTHER_ID }),
      ),
    );
    go(`/licences/${PARENT_ID}`);
    renderWithClient(<App />);
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "Select licence 1" }));
    const notice = await screen.findByRole("alert");
    expect(notice).toHaveTextContent("already in your list");
    await user.click(within(notice).getByRole("button", { name: "Open it" }));

    expect(await screen.findByLabelText("Full name")).toBeInTheDocument();
    expect(window.location.pathname).toBe(`/licences/${OTHER_ID}`);
  });
});

describe("a licence page", () => {
  it("says whether it is a draft or saved, and flags an expired licence", async () => {
    const expired = sampleState({
      extraction: { ...sampleState().extraction!, licence: sampleLicence({ date_of_expiry: field("2020-01-01") }) },
    });
    mockDocuments({ [DOC_ID]: expired });
    go(`/licences/${DOC_ID}`);
    renderWithClient(<App />);

    await screen.findByLabelText("Full name");
    expect(screen.getByText("Draft")).toBeInTheDocument();
    expect(screen.getByText("Expired")).toBeInTheDocument();
    expect(screen.getByText("MH12 20190001234", { selector: "span" })).toBeInTheDocument();
  });

  it("marks a saved licence and shows the user's own corrections", async () => {
    mockDocuments({
      [DOC_ID]: sampleState({
        document: { ...sampleState().document, saved: true },
        saved_values: { full_name: "SAVED NAME", vehicle_classes: [], other_fields: [] },
      }),
    });
    go(`/licences/${DOC_ID}`);
    renderWithClient(<App />);

    expect(await screen.findByRole("heading", { name: "SAVED NAME" })).toBeInTheDocument();
    expect(screen.getByText("Saved", { selector: "span" })).toBeInTheDocument();
    expect(screen.getByLabelText("Full name")).toHaveValue("SAVED NAME");
  });

  it("switches between the form and the chat", async () => {
    mockDocuments({ [DOC_ID]: sampleState() });
    go(`/licences/${DOC_ID}`);
    renderWithClient(<App />);
    const user = userEvent.setup();

    await screen.findByLabelText("Full name");
    await user.click(screen.getByRole("tab", { name: "Ask the document" }));
    expect(await screen.findByLabelText(/ask a question/i)).toBeInTheDocument();
    expect(screen.queryByLabelText("Full name")).not.toBeInTheDocument();
    await user.click(screen.getByRole("tab", { name: "Extracted data" }));
    expect(await screen.findByLabelText("Full name")).toBeInTheDocument();
  });

  it("deletes after confirmation, returns to the list, and confirms with a message", async () => {
    const list = mockList([summary()]);
    mockDocuments({ [DOC_ID]: sampleState() });
    go(`/licences/${DOC_ID}`);
    renderWithClient(<App />);
    const user = userEvent.setup();

    await screen.findByLabelText("Full name");
    await user.click(screen.getByRole("button", { name: "Delete" }));
    expect(list.deleted).toEqual([]); // not until confirmed
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Delete" }));

    expect(await screen.findByRole("heading", { name: "Licences" })).toBeInTheDocument();
    expect(list.deleted).toEqual([DOC_ID]);
    expect(window.location.pathname).toBe("/");
    expect(await screen.findByText("Deleted “ROHAN ANIL DESHMUKH”")).toBeInTheDocument();
    expect(await screen.findByText("No licences yet")).toBeInTheDocument();
  });

  it("stays put when the delete is cancelled or fails", async () => {
    mockList([summary()]);
    mockDocuments({ [DOC_ID]: sampleState() });
    server.use(http.delete("*/api/documents/:id", () => apiError(500, "INTERNAL", "Something went wrong. Please try again.")));
    go(`/licences/${DOC_ID}`);
    renderWithClient(<App />);
    const user = userEvent.setup();

    await screen.findByLabelText("Full name");
    await user.click(screen.getByRole("button", { name: "Delete" }));
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Delete" }));
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Delete" }));
    expect(await within(screen.getByRole("dialog")).findByRole("alert")).toHaveTextContent("Something went wrong");
    expect(window.location.pathname).toBe(`/licences/${DOC_ID}`);
  });
});

describe("saving", () => {
  const savedResponse = { saved_at: "2026-12-05T10:05:00Z", changed_fields: [] as string[], issues: [] };
  const waitForSave = () => waitFor(() => expect(screen.getByRole("button", { name: "Save" })).toBeEnabled(), { timeout: 3000 });

  it("stays on the page with a clear success state and the way forward", async () => {
    mockList([summary()]);
    mockDocuments({ [DOC_ID]: sampleState() });
    server.use(http.put(`*/api/documents/${DOC_ID}/record`, () => HttpResponse.json(savedResponse)));
    go(`/licences/${DOC_ID}`);
    renderWithClient(<App />);
    const user = userEvent.setup();

    await screen.findByLabelText("Full name");
    await waitForSave();
    await user.click(screen.getByRole("button", { name: "Save" }));

    expect(await screen.findByRole("status")).toHaveTextContent(/Saved/);
    expect(window.location.pathname).toBe(`/licences/${DOC_ID}`); // still here: they can check it
    expect(screen.getByLabelText("Full name")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Back to all licences" }));
    expect(await screen.findByRole("heading", { name: "Licences" })).toBeInTheDocument();
    expect(window.location.pathname).toBe("/");
  });

  it("can go straight on to another upload", async () => {
    mockList([summary()]);
    mockDocuments({ [DOC_ID]: sampleState() });
    server.use(http.put(`*/api/documents/${DOC_ID}/record`, () => HttpResponse.json(savedResponse)));
    go(`/licences/${DOC_ID}`);
    renderWithClient(<App />);
    const user = userEvent.setup();

    await screen.findByLabelText("Full name");
    await waitForSave();
    await user.click(screen.getByRole("button", { name: "Save" }));
    await user.click(await screen.findByRole("button", { name: "Upload another" }));

    expect(await screen.findByLabelText(/drop a driving licence/i)).toBeInTheDocument();
    expect(window.location.pathname).toBe("/upload");
  });

  it("refuses a number that belongs to another licence, and offers to open that one", async () => {
    mockList([summary()]);
    mockDocuments({
      [DOC_ID]: sampleState(),
      [OTHER_ID]: sampleState({ document: { ...sampleState().document, id: OTHER_ID } }),
    });
    server.use(
      http.put(`*/api/documents/${DOC_ID}/record`, () =>
        apiError(409, "DUPLICATE_LICENCE", "A licence with number DL-0420110005678 is already in your list.", [], { existing_id: OTHER_ID }),
      ),
    );
    go(`/licences/${DOC_ID}`);
    renderWithClient(<App />);
    const user = userEvent.setup();

    await screen.findByLabelText("Full name");
    await waitForSave();
    await user.click(screen.getByRole("button", { name: "Save" }));

    const notice = await screen.findByRole("alert");
    expect(notice).toHaveTextContent("already in your list");
    expect(screen.queryByRole("button", { name: "Back to all licences" })).not.toBeInTheDocument(); // not saved

    await user.click(within(notice).getByRole("button", { name: "Open the other licence" }));

    expect(window.location.pathname).toBe(`/licences/${OTHER_ID}`);
  });
});

describe("theme", () => {
  it("can be switched from any page and persists", async () => {
    go("/");
    renderWithClient(<App />);
    const user = userEvent.setup();

    await user.click(screen.getAllByRole("button", { name: "Switch to dark theme" })[0]);

    expect(document.documentElement).toHaveClass("dark");
    expect(localStorage.getItem("theme")).toBe("dark");
  });
});
