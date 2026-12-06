import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { UploadPanel, checkFile } from "./UploadPanel";

const file = (name: string, type: string, size = 1000) =>
  new File([new Uint8Array(size)], name, { type });

describe("checkFile", () => {
  it("accepts JPG and PNG", () => {
    expect(checkFile(file("a.jpg", "image/jpeg"))).toBeNull();
    expect(checkFile(file("a.png", "image/png"))).toBeNull();
  });
  it("rejects other types and oversized files with a friendly message", () => {
    expect(checkFile(file("a.pdf", "application/pdf"))).toMatch(/JPG or PNG/);
    expect(checkFile(file("a.gif", "image/gif"))).toMatch(/JPG or PNG/);
    expect(checkFile(file("big.png", "image/png", 9 * 1024 * 1024))).toMatch(/8 MB/);
  });
});

describe("UploadPanel", () => {
  it("passes a valid file up", async () => {
    const onFile = vi.fn();
    render(<UploadPanel onFile={onFile} busy={false} />);

    await userEvent.upload(screen.getByLabelText(/drop a driving licence/i), file("l.png", "image/png"));

    expect(onFile).toHaveBeenCalledOnce();
    expect(onFile.mock.calls[0][0].name).toBe("l.png");
  });

  it("does not pass an unsupported file up, and says why", async () => {
    const onFile = vi.fn();
    render(<UploadPanel onFile={onFile} busy={false} />);

    await userEvent.upload(
      screen.getByLabelText(/drop a driving licence/i),
      file("l.pdf", "application/pdf"),
      { applyAccept: false },
    );

    expect(onFile).not.toHaveBeenCalled();
    expect(screen.getByRole("alert")).toHaveTextContent(/JPG or PNG/);
  });

  it("shows progress while busy and blocks further uploads", () => {
    render(<UploadPanel onFile={vi.fn()} busy />);
    expect(screen.getByRole("status")).toHaveTextContent(/reading the licence/i);
    expect(screen.getByLabelText(/drop a driving licence/i)).toBeDisabled();
  });

  it("shows a server error", () => {
    render(<UploadPanel onFile={vi.fn()} busy={false} error="Only JPEG and PNG images are supported." />);
    expect(screen.getByRole("alert")).toHaveTextContent("Only JPEG and PNG images are supported.");
  });
});
