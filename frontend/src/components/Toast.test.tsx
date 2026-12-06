import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ToastProvider, useToast } from "./Toast";

function Trigger({ tone }: { tone?: "success" | "info" | "error" }) {
  const toast = useToast();
  return <button onClick={() => toast("Saved it", tone)}>go</button>;
}

describe("Toast", () => {
  beforeEach(() => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  it("shows a message and removes it by itself", async () => {
    render(
      <ToastProvider>
        <Trigger />
      </ToastProvider>,
    );
    await userEvent.setup({ advanceTimers: vi.advanceTimersByTime }).click(screen.getByRole("button", { name: "go" }));

    expect(screen.getByRole("status")).toHaveTextContent("Saved it");
    act(() => {
      vi.advanceTimersByTime(5000);
    });
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });

  it("can be dismissed early", async () => {
    render(
      <ToastProvider>
        <Trigger />
      </ToastProvider>,
    );
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    await user.click(screen.getByRole("button", { name: "go" }));

    await user.click(screen.getByRole("button", { name: "Dismiss" }));

    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });

  it("stacks several messages", async () => {
    render(
      <ToastProvider>
        <Trigger />
      </ToastProvider>,
    );
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    await user.click(screen.getByRole("button", { name: "go" }));
    await user.click(screen.getByRole("button", { name: "go" }));
    expect(screen.getAllByRole("status")).toHaveLength(2);
  });

  it("is harmless outside a provider (isolated component tests)", async () => {
    render(<Trigger />);
    await userEvent.click(screen.getByRole("button", { name: "go" }));
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });
});
