import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse, http } from "msw";
import { describe, expect, it } from "vitest";

import type { DocumentSummary } from "../../api/types";
import { DOC_ID, daysFromNow, summary } from "../../test/fixtures";
import { renderWithClient } from "../../test/render";
import { apiError, server } from "../../test/server";
import { HomePage } from "./HomePage";

const SAVED = "d".repeat(32);
const PICKER = "e".repeat(32);
const EXPIRED = "f".repeat(32);
const SOON = "1".repeat(32);

const rows = (): DocumentSummary[] => [
  // Uploaded "just now" relative to the real clock: a fixed timestamp slowly stops saying so.
  summary({ id: DOC_ID, date_of_expiry: "2099-01-01", created_at: new Date().toISOString() }),
  summary({
    id: SAVED,
    saved: true,
    full_name: "PRIYA SHARMA",
    licence_number: "DL-0420110005678",
    date_of_expiry: "2099-01-01",
    expires_at: null,
  }),
  summary({ id: PICKER, kind: "needs_selection", full_name: null, licence_number: null, date_of_expiry: null }),
  summary({ id: EXPIRED, saved: true, full_name: "OLD TIMER", licence_number: "UP1420100000001", date_of_expiry: "2020-01-01", expires_at: null }),
  summary({ id: SOON, saved: true, full_name: "SOON SINGH", licence_number: "KA0120180000002", date_of_expiry: daysFromNow(30), expires_at: null }),
];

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

const table = () => screen.findByRole("table", { name: "Licences" });
const dataRows = async () => within(await table()).getAllByRole("row").slice(1); // minus the header row

describe("Home: summary", () => {
  it("counts total, saved, drafts and what needs attention", async () => {
    mockList(rows());
    renderWithClient(<HomePage />);
    await table();

    const stat = (label: string) => within(screen.getByRole("region", { name: "Summary" })).getByText(label).parentElement!;
    expect(stat("Total")).toHaveTextContent("5");
    expect(stat("Saved")).toHaveTextContent("3");
    expect(stat("Drafts")).toHaveTextContent("2");
    expect(stat("Needs attention")).toHaveTextContent("2"); // one expired, one expiring in 30 days
  });

  it("flags expired and soon-to-expire licences in the table", async () => {
    mockList(rows());
    renderWithClient(<HomePage />);

    const all = await dataRows();
    const rowOf = (name: string) => all.find((r) => within(r).queryByText(name))!;

    expect(within(rowOf("OLD TIMER")).getByText("Expired")).toBeInTheDocument();
    expect(within(rowOf("SOON SINGH")).getByText("Expires in 30 d")).toBeInTheDocument();
    expect(within(rowOf("PRIYA SHARMA")).queryByText(/Expire/)).not.toBeInTheDocument();
    expect(within(rowOf("Several licences")).getByText("—")).toBeInTheDocument();
  });

  it("describes each licence: name, number and status", async () => {
    mockList(rows());
    renderWithClient(<HomePage />);
    const all = await dataRows();

    expect(all).toHaveLength(5);
    expect(screen.getByText("DL-0420110005678")).toBeInTheDocument();
    expect(screen.getByText("Choose which licence to read")).toBeInTheDocument();
    expect(screen.getAllByText("Saved", { selector: "span" }).length).toBeGreaterThan(0);
    expect(screen.getByText(/^Draft ·/)).toBeInTheDocument();
    expect(screen.getByText("Pick a licence")).toBeInTheDocument();
  });
});

describe("Home: finding a licence", () => {
  it("filters by status, with counts, and shows which filter is active", async () => {
    mockList(rows());
    renderWithClient(<HomePage />);
    await table();
    const user = userEvent.setup();
    const filters = screen.getByRole("group", { name: "Filter by status" });

    expect(within(filters).getByRole("button", { name: /^All/ })).toHaveAttribute("aria-pressed", "true");
    expect(within(filters).getByRole("button", { name: /^Drafts/ })).toHaveTextContent("2");

    await user.click(within(filters).getByRole("button", { name: /^Drafts/ }));
    expect(await dataRows()).toHaveLength(2);
    expect(within(filters).getByRole("button", { name: /^Drafts/ })).toHaveAttribute("aria-pressed", "true");

    await user.click(within(filters).getByRole("button", { name: /^Saved/ }));
    expect(await dataRows()).toHaveLength(3);
  });

  it("searches by name or by number, ignoring case, spaces and punctuation", async () => {
    mockList(rows());
    renderWithClient(<HomePage />);
    await table();
    const user = userEvent.setup();
    const search = screen.getByRole("searchbox", { name: "Search licences" });

    await user.type(search, "priya");
    expect(await dataRows()).toHaveLength(1);

    await user.clear(search);
    await user.type(search, "mh12 2019-0001");
    const [only] = await dataRows();
    expect(only).toHaveTextContent("ROHAN ANIL DESHMUKH");
  });

  it("explains when nothing matches, and clears the filters", async () => {
    mockList(rows());
    renderWithClient(<HomePage />);
    await table();
    const user = userEvent.setup();

    await user.type(screen.getByRole("searchbox", { name: "Search licences" }), "zzzz");
    expect(await screen.findByText("No licences match")).toBeInTheDocument();
    expect(screen.queryByRole("table")).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Clear filters" }));

    expect(await dataRows()).toHaveLength(5);
    expect(screen.getByRole("searchbox", { name: "Search licences" })).toHaveValue("");
  });
});

describe("Home: opening and deleting", () => {
  it("opens a licence from its name", async () => {
    mockList(rows());
    renderWithClient(<HomePage />);
    await userEvent.click(await screen.findByRole("link", { name: "PRIYA SHARMA" }));
    expect(window.location.pathname).toBe(`/licences/${SAVED}`);
  });

  it("opens a licence from anywhere on its row", async () => {
    mockList(rows());
    renderWithClient(<HomePage />);
    const [first] = await dataRows();
    await userEvent.click(within(first).getByText("just now"));
    expect(window.location.pathname).toMatch(/^\/licences\/[0-9a-f]{32}$/);
  });

  it("asks before deleting, then removes the row and says so", async () => {
    const list = mockList(rows());
    renderWithClient(<HomePage />);
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "Delete PRIYA SHARMA" }));

    expect(window.location.pathname).toBe("/"); // the delete button did not also open the row
    const dialog = screen.getByRole("dialog", { name: "Delete this licence?" });
    expect(dialog).toHaveTextContent("PRIYA SHARMA");
    expect(list.deleted).toEqual([]);

    await user.click(within(dialog).getByRole("button", { name: "Delete" }));

    await waitFor(() => expect(list.deleted).toEqual([SAVED]));
    await waitFor(() => expect(screen.queryByRole("link", { name: "PRIYA SHARMA" })).not.toBeInTheDocument());
    expect(screen.getByText("Deleted “PRIYA SHARMA”")).toBeInTheDocument(); // the toast
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("keeps everything when the user cancels", async () => {
    const list = mockList(rows());
    renderWithClient(<HomePage />);
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "Delete PRIYA SHARMA" }));
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Cancel" }));

    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(list.deleted).toEqual([]);
    expect(await dataRows()).toHaveLength(5);
  });

  it("shows a failed delete inside the dialog", async () => {
    mockList(rows());
    server.use(http.delete("*/api/documents/:id", () => apiError(404, "NOT_FOUND", "Document not found.")));
    renderWithClient(<HomePage />);
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "Delete PRIYA SHARMA" }));
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Delete" }));

    expect(await within(screen.getByRole("dialog")).findByRole("alert")).toHaveTextContent("Document not found.");
  });
});

describe("Home: states", () => {
  it("welcomes a first-time user with a way to upload", async () => {
    mockList([]);
    renderWithClient(<HomePage />);

    expect(await screen.findByText("No licences yet")).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Summary" })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("link", { name: /Upload your first licence/ }));
    expect(window.location.pathname).toBe("/upload");
  });

  it("always offers the upload button in the header", async () => {
    mockList(rows());
    renderWithClient(<HomePage />);
    await table();
    expect(screen.getAllByRole("link", { name: /Upload licence/ })[0]).toHaveAttribute("href", "/upload");
  });

  it("shows placeholders while loading", async () => {
    let release!: () => void;
    const gate = new Promise<void>((resolve) => (release = resolve));
    server.use(
      http.get("*/api/documents", async () => {
        await gate;
        return HttpResponse.json([]);
      }),
    );
    renderWithClient(<HomePage />);

    expect(screen.getByRole("status", { name: "Loading licences" })).toBeInTheDocument();
    release();
    expect(await screen.findByText("No licences yet")).toBeInTheDocument();
  });

  it("reports a failure and retries", async () => {
    let fail = true;
    server.use(
      http.get("*/api/documents", () =>
        fail ? apiError(500, "INTERNAL", "Something went wrong.") : HttpResponse.json([summary()]),
      ),
    );
    renderWithClient(<HomePage />);

    expect(await screen.findByRole("alert")).toHaveTextContent("Could not load your licences.");
    fail = false;
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));

    expect(await screen.findByRole("link", { name: "ROHAN ANIL DESHMUKH" })).toBeInTheDocument();
  });
});
