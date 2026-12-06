import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse, http } from "msw";
import { describe, expect, it, vi } from "vitest";

import { DOC_ID, box, message } from "../../test/fixtures";
import { renderWithClient } from "../../test/render";
import { apiError, server } from "../../test/server";
import { ChatPanel } from "./ChatPanel";

const history = (messages: unknown[]) =>
  http.get(`*/api/documents/${DOC_ID}/chat`, () => HttpResponse.json(messages));

describe("ChatPanel", () => {
  it("offers suggested questions on an empty conversation, and asking one shows the answer", async () => {
    let asked: string | null = null;
    const stored: unknown[] = [];
    server.use(
      http.get(`*/api/documents/${DOC_ID}/chat`, () => HttpResponse.json(stored)),
      http.post(`*/api/documents/${DOC_ID}/chat`, async ({ request }) => {
        asked = ((await request.json()) as { question: string }).question;
        stored.push(
          message({ id: 1, role: "user", content: asked }),
          message({
            id: 2,
            content: "It expires on 15-06-2034.",
            found: true,
            citations: [{ line_id: "L02", quote: "Valid Till: 15-06-2034", page: 1, box: box(0.2) }],
          }),
        );
        return HttpResponse.json({
          message_id: 2,
          answer: "It expires on 15-06-2034.",
          found: true,
          grounded: true,
          citations: [],
        });
      }),
    );
    renderWithClient(<ChatPanel documentId={DOC_ID} onHighlight={vi.fn()} />);

    await userEvent.click(await screen.findByRole("button", { name: "What is the licence expiry date?" }));

    expect(await screen.findByText("It expires on 15-06-2034.")).toBeInTheDocument();
    expect(asked).toBe("What is the licence expiry date?");
    expect(screen.getByText("What is the licence expiry date?", { selector: "div" })).toBeInTheDocument();
  });

  it("clicking a source highlights that line on the document", async () => {
    server.use(
      history([
        message({ id: 1, role: "user", content: "Expiry?" }),
        message({
          id: 2,
          content: "15-06-2034",
          found: true,
          citations: [{ line_id: "L02", quote: "Valid Till: 15-06-2034", page: 1, box: box(0.2) }],
        }),
      ]),
    );
    const onHighlight = vi.fn();
    renderWithClient(<ChatPanel documentId={DOC_ID} onHighlight={onHighlight} />);

    await userEvent.click(await screen.findByRole("button", { name: /Valid Till: 15-06-2034/ }));

    expect(onHighlight).toHaveBeenCalledWith({ boxes: [box(0.2)], label: "Page 1" });
  });

  it("marks answers the document does not support, and shows no sources for them", async () => {
    server.use(
      history([
        message({ id: 1, role: "user", content: "Nationality?" }),
        message({ id: 2, content: "Nationality is not stated on the document.", found: false }),
      ]),
    );
    renderWithClient(<ChatPanel documentId={DOC_ID} onHighlight={vi.fn()} />);

    expect(await screen.findByText("Not stated in the document")).toBeInTheDocument();
    expect(screen.getByText("Nationality is not stated on the document.")).toBeInTheDocument();
    expect(screen.queryByText("Source:")).not.toBeInTheDocument();
  });

  it("is honest when an answer has no line to point at", async () => {
    server.use(
      history([
        message({ id: 1, role: "user", content: "Blood group?" }),
        message({ id: 2, content: "O+", found: true, citations: [] }),
      ]),
    );
    renderWithClient(<ChatPanel documentId={DOC_ID} onHighlight={vi.fn()} />);

    expect(await screen.findByText(/no matching text line to point to/i)).toBeInTheDocument();
  });

  it("shows the error and keeps the typed question so it can be retried", async () => {
    server.use(
      history([]),
      http.post(`*/api/documents/${DOC_ID}/chat`, () =>
        apiError(429, "LLM_RATE_LIMITED", "The AI service is busy. Please retry shortly."),
      ),
    );
    renderWithClient(<ChatPanel documentId={DOC_ID} onHighlight={vi.fn()} />);

    const input = await screen.findByLabelText(/ask a question/i);
    await userEvent.type(input, "What is the number?");
    await userEvent.click(screen.getByRole("button", { name: "Ask" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("The AI service is busy");
    await waitFor(() => expect(input).toHaveValue("What is the number?"));
  });

  it("does not send an empty question", async () => {
    server.use(history([]));
    renderWithClient(<ChatPanel documentId={DOC_ID} onHighlight={vi.fn()} />);
    await screen.findByLabelText(/ask a question/i);
    expect(screen.getByRole("button", { name: "Ask" })).toBeDisabled();
  });
});
