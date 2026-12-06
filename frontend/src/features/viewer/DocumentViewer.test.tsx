import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { DocumentViewer } from "./DocumentViewer";

const SRC = "/api/documents/x/image";

describe("DocumentViewer", () => {
  it("draws one outline per highlight box, positioned as percentages of the image", () => {
    render(
      <DocumentViewer
        src={SRC}
        alt="licence"
        highlight={{
          boxes: [
            { x0: 0.1, y0: 0.2, x1: 0.5, y1: 0.3 },
            { x0: 0.1, y0: 0.35, x1: 0.6, y1: 0.45 },
          ],
          label: "Address",
        }}
      />,
    );

    const boxes = screen.getAllByTestId("highlight-box");
    expect(boxes).toHaveLength(2);
    expect(boxes[0].style.left).toBe("9.6%"); // x0 minus a small pad
    expect(boxes[0].style.top).toBe("19.6%");
    expect(screen.getByText("Address")).toBeInTheDocument();
  });

  it("draws nothing when there is no highlight", () => {
    render(<DocumentViewer src={SRC} alt="licence" highlight={null} />);
    expect(screen.queryByTestId("highlight-box")).not.toBeInTheDocument();
  });

  it("keeps outlines inside the image even for boxes at the edge", () => {
    render(
      <DocumentViewer src={SRC} alt="licence" highlight={{ boxes: [{ x0: 0, y0: 0, x1: 1, y1: 1 }] }} />,
    );
    const style = screen.getByTestId("highlight-box").style;
    expect(style.left).toBe("0%");
    expect(style.width).toBe("100%");
  });

  it("lets the user pick a licence from the candidates", async () => {
    const onSelect = vi.fn();
    render(
      <DocumentViewer
        src={SRC}
        alt="two licences"
        candidates={[
          { x0: 0, y0: 0, x1: 0.5, y1: 1 },
          { x0: 0.5, y0: 0, x1: 1, y1: 1 },
        ]}
        onSelectCandidate={onSelect}
      />,
    );

    await userEvent.click(screen.getByRole("button", { name: "Select licence 2" }));

    expect(onSelect).toHaveBeenCalledExactlyOnceWith(1);
    expect(screen.getByRole("button", { name: "Select licence 1" })).toBeInTheDocument();
  });

  it("disables the picker while a selection is being processed", () => {
    render(
      <DocumentViewer
        src={SRC}
        alt="x"
        candidates={[{ x0: 0, y0: 0, x1: 1, y1: 1 }]}
        onSelectCandidate={vi.fn()}
        disabled
      />,
    );
    expect(screen.getByRole("button", { name: "Select licence 1" })).toBeDisabled();
  });

  it("zooms within limits", async () => {
    render(<DocumentViewer src={SRC} alt="licence" />);
    const zoomIn = screen.getByRole("button", { name: "Zoom in" });
    const zoomOut = screen.getByRole("button", { name: "Zoom out" });

    expect(zoomOut).toBeDisabled();
    await userEvent.click(zoomIn);
    expect(screen.getByText("150%")).toBeInTheDocument();
    for (let i = 0; i < 3; i++) await userEvent.click(zoomIn); // 200, 250, 300
    expect(screen.getByText("300%")).toBeInTheDocument();
    expect(zoomIn).toBeDisabled();
  });
});
