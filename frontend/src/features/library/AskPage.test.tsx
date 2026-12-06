import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse, http } from "msw";
import { describe, expect, it } from "vitest";

import { libraryAnswer, summary } from "../../test/fixtures";
import { renderWithClient } from "../../test/render";
import { apiError, server } from "../../test/server";
import { AskPage } from "./AskPage";

const saved = (n: number) =>
  http.get("*/api/documents", () =>
    HttpResponse.json(
      Array.from({ length: n }, (_, i) =>
        summary({ id: String(i).repeat(32), saved: true, expires_at: null }),
      ),
    ),
  );

const answerWith = (body: unknown, onAsk?: (question: string) => void) =>
  http.post("*/api/library/ask", async ({ request }) => {
    onAsk?.(((await request.json()) as { question: string }).question);
    return HttpResponse.json(body as Record<string, unknown>);
  });

describe("AskPage", () => {
  it("explains there is nothing to search yet, and points to upload, when nothing is saved", async () => {
    server.use(saved(0));
    renderWithClient(<AskPage />);

    expect(await screen.findByText("Nothing to search yet")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Upload a licence" })).toHaveAttribute("href", "/upload");
    expect(screen.getByLabelText("Ask a question about your saved licences")).toBeDisabled();
    expect(screen.queryByRole("button", { name: /expired/ })).not.toBeInTheDocument();
  });

  it("says how many saved licences can be searched and offers example questions", async () => {
    server.use(saved(3));
    renderWithClient(<AskPage />);

    expect(await screen.findByText("3 saved licences can be searched.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Who holds an HMV class?" })).toBeInTheDocument();
  });

  it("asks a question and shows the answer with sources that open the licence", async () => {
    let asked = "";
    server.use(saved(3), answerWith(libraryAnswer(), (q) => (asked = q)));
    renderWithClient(<AskPage />);

    await userEvent.click(await screen.findByRole("button", { name: "Who holds an HMV class?" }));

    expect(await screen.findByText("BILAL KHAN (MH12 20190000002) holds HMV.")).toBeInTheDocument();
    expect(asked).toBe("Who holds an HMV class?");
    const source = screen.getByRole("link", { name: "BILAL KHAN · MH12 20190000002" });
    expect(source).toHaveAttribute("href", `/licences/${"b".repeat(32)}`);
    expect(screen.getByText("Searched all 3 saved licences")).toBeInTheDocument();
  });

  it("shows how the answer was found: the ranking, and why each licence was included", async () => {
    server.use(saved(3), answerWith(libraryAnswer()));
    renderWithClient(<AskPage />);
    await userEvent.type(await screen.findByLabelText(/Ask a question/), "Who holds HMV?{Enter}");

    await userEvent.click(await screen.findByText("How this was found"));

    const list = screen.getByRole("list", { name: "Licences the answer was based on" });
    const rows = within(list).getAllByRole("listitem");
    expect(rows[0]).toHaveTextContent("1.BILAL KHAN");
    expect(rows[0]).toHaveTextContent("matched by both · similarity 0.83");
    expect(rows[1]).toHaveTextContent("listed, no match");
    expect(screen.getByText(/Searched by meaning and by keyword/)).toBeInTheDocument();
  });

  it("is upfront when only part of a bigger set was read, and shows the filters it applied", async () => {
    const base = libraryAnswer();
    server.use(
      saved(40),
      answerWith(
        libraryAnswer({
          retrieval: {
            ...base.retrieval,
            total: 40,
            matching: 17,
            shown: 8,
            complete: false,
            filters: ["expires before 2030-01-01"],
          },
        }),
      ),
    );
    renderWithClient(<AskPage />);
    await userEvent.type(await screen.findByLabelText(/Ask a question/), "Which expire before 2030?{Enter}");

    expect(await screen.findByText("Based on the 8 most relevant of 17 matches")).toBeInTheDocument();
    await userEvent.click(screen.getByText("How this was found"));
    expect(screen.getByText("expires before 2030-01-01")).toBeInTheDocument();
  });

  it("calls them licences, not matches, when nothing was filtered", async () => {
    const base = libraryAnswer();
    server.use(
      saved(16),
      answerWith(
        libraryAnswer({
          retrieval: { ...base.retrieval, total: 16, matching: 16, shown: 8, complete: false },
        }),
      ),
    );
    renderWithClient(<AskPage />);
    await userEvent.type(await screen.findByLabelText(/Ask a question/), "Who is Devika?{Enter}");

    expect(await screen.findByText("Based on the 8 most relevant of 16 licences")).toBeInTheDocument();
  });

  it("shows the first few sources and lets you expand the rest", async () => {
    const base = libraryAnswer();
    const many = Array.from({ length: 5 }, (_, i) => ({
      ...base.citations[0],
      ref: `R${i + 1}`,
      document_id: String(i).repeat(32),
      holder: `PERSON ${i + 1}`,
    }));
    server.use(saved(5), answerWith(libraryAnswer({ citations: many })));
    renderWithClient(<AskPage />);
    await userEvent.type(await screen.findByLabelText(/Ask a question/), "everyone{Enter}");

    expect(await screen.findByRole("link", { name: /PERSON 3/ })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /PERSON 4/ })).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "+2 more" }));

    expect(screen.getByRole("link", { name: /PERSON 5/ })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Show fewer" }));
    expect(screen.queryByRole("link", { name: /PERSON 5/ })).not.toBeInTheDocument();
  });

  it("says so when it had to fall back to keyword search", async () => {
    const base = libraryAnswer();
    server.use(
      saved(3),
      answerWith(libraryAnswer({ retrieval: { ...base.retrieval, semantic: false } })),
    );
    renderWithClient(<AskPage />);
    await userEvent.type(await screen.findByLabelText(/Ask a question/), "hmv{Enter}");

    await userEvent.click(await screen.findByText("How this was found"));

    expect(screen.getByText(/keyword only/)).toBeInTheDocument();
  });

  it("marks answers the saved licences do not support, with no sources", async () => {
    server.use(
      saved(3),
      answerWith(
        libraryAnswer({
          answer: "Nationality is not stated on any saved licence.",
          found: false,
          grounded: false,
          citations: [],
        }),
      ),
    );
    renderWithClient(<AskPage />);
    await userEvent.type(await screen.findByLabelText(/Ask a question/), "Nationality?{Enter}");

    expect(await screen.findByText("Not stated in your saved licences")).toBeInTheDocument();
    expect(screen.queryByText("Sources:")).not.toBeInTheDocument();
  });

  it("keeps the question in the box when the request fails, so it can be retried", async () => {
    server.use(
      saved(3),
      http.post("*/api/library/ask", () => apiError(429, "LLM_RATE_LIMITED", "The AI service is busy.")),
    );
    renderWithClient(<AskPage />);
    const box = await screen.findByLabelText(/Ask a question/);

    await userEvent.type(box, "Who holds HMV?{Enter}");

    expect(await screen.findByRole("alert")).toHaveTextContent("The AI service is busy.");
    expect(box).toHaveValue("Who holds HMV?");
  });

  it("keeps earlier questions and answers on screen as new ones are asked", async () => {
    let n = 0;
    server.use(
      saved(3),
      http.post("*/api/library/ask", () =>
        HttpResponse.json(libraryAnswer({ answer: `Answer number ${++n}.` })),
      ),
    );
    renderWithClient(<AskPage />);
    const box = await screen.findByLabelText(/Ask a question/);

    await userEvent.type(box, "first{Enter}");
    await screen.findByText("Answer number 1.");
    await userEvent.type(box, "second{Enter}");

    expect(await screen.findByText("Answer number 2.")).toBeInTheDocument();
    expect(screen.getByText("Answer number 1.")).toBeInTheDocument();
  });
});
