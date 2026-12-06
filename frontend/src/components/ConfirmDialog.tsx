import { useEffect, useId, useRef } from "react";

import { Button } from "./ui";

interface Props {
  title: string;
  message: string;
  confirmLabel: string;
  onConfirm: () => void;
  onCancel: () => void;
  busy?: boolean;
  /** Shown inside the dialog when the action failed, so the user can retry or cancel. */
  error?: string | null;
}

/** A small modal for destructive actions. Cancel has focus first, so Enter cannot delete by accident. */
export function ConfirmDialog({ title, message, confirmLabel, onConfirm, onCancel, busy, error }: Props) {
  const titleId = useId();
  const cancelRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    cancelRef.current?.focus();
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") onCancel();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onCancel]);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      <div
        data-testid="dialog-backdrop"
        className="absolute inset-0 bg-overlay backdrop-blur-[1px]"
        onClick={busy ? undefined : onCancel}
      />
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        className="relative w-full max-w-sm rounded-xl border border-line bg-surface p-5 shadow-2xl"
      >
        <h2 id={titleId} className="text-base font-semibold text-fg">
          {title}
        </h2>
        <p className="mt-2 text-sm text-muted">{message}</p>
        {error && (
          <p role="alert" className="mt-3 rounded-md bg-danger-soft px-3 py-2 text-sm text-danger-text">
            {error}
          </p>
        )}
        <div className="mt-5 flex justify-end gap-2">
          <button
            ref={cancelRef}
            type="button"
            disabled={busy}
            onClick={onCancel}
            className="rounded-lg border border-line-strong bg-surface px-3.5 py-2 text-sm font-medium text-fg hover:bg-surface-2 focus:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:opacity-50"
          >
            Cancel
          </button>
          <Button variant="danger-solid" disabled={busy} onClick={onConfirm}>
            {busy ? "Deleting…" : confirmLabel}
          </Button>
        </div>
      </div>
    </div>
  );
}
