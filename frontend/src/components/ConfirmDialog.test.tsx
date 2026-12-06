import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { ConfirmDialog } from "./ConfirmDialog";

function setup(props: Partial<React.ComponentProps<typeof ConfirmDialog>> = {}) {
  const onConfirm = vi.fn();
  const onCancel = vi.fn();
  render(
    <ConfirmDialog
      title="Delete this licence?"
      message="It will be removed."
      confirmLabel="Delete"
      onConfirm={onConfirm}
      onCancel={onCancel}
      {...props}
    />,
  );
  return { onConfirm, onCancel, user: userEvent.setup() };
}

describe("ConfirmDialog", () => {
  it("is an accessible modal dialog with its title and message", () => {
    setup();
    const dialog = screen.getByRole("dialog", { name: "Delete this licence?" });
    expect(dialog).toHaveAttribute("aria-modal", "true");
    expect(dialog).toHaveTextContent("It will be removed.");
  });

  it("focuses Cancel first, so pressing Enter cannot delete by accident", async () => {
    const { onConfirm, user } = setup();
    expect(screen.getByRole("button", { name: "Cancel" })).toHaveFocus();
    await user.keyboard("{Enter}");
    expect(onConfirm).not.toHaveBeenCalled();
  });

  it("confirms and cancels", async () => {
    const { onConfirm, onCancel, user } = setup();
    await user.click(screen.getByRole("button", { name: "Delete" }));
    expect(onConfirm).toHaveBeenCalledOnce();
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(onCancel).toHaveBeenCalledOnce();
  });

  it("cancels on Escape and on a click outside the box", async () => {
    const { onCancel, user } = setup();
    await user.keyboard("{Escape}");
    await user.click(screen.getByTestId("dialog-backdrop"));
    expect(onCancel).toHaveBeenCalledTimes(2);
  });

  it("locks everything while the action is running, so it cannot be dismissed or repeated", async () => {
    const { onConfirm, onCancel, user } = setup({ busy: true });
    expect(screen.getByRole("button", { name: "Deleting…" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Cancel" })).toBeDisabled();
    await user.click(screen.getByTestId("dialog-backdrop"));
    expect(onConfirm).not.toHaveBeenCalled();
    expect(onCancel).not.toHaveBeenCalled();
  });

  it("shows a failure inside the dialog", () => {
    setup({ error: "Could not delete. Try again." });
    expect(screen.getByRole("alert")).toHaveTextContent("Could not delete. Try again.");
  });
});
