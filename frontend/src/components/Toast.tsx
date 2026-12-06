import { type ReactNode, createContext, useCallback, useContext, useState } from "react";

import { CheckIcon, CloseIcon } from "./icons";
import { cx } from "./ui";

type ToastTone = "success" | "info" | "error";
interface ToastItem {
  id: number;
  message: string;
  tone: ToastTone;
}

const DISMISS_AFTER_MS = 4500;
let nextId = 1;

const ToastContext = createContext<(message: string, tone?: ToastTone) => void>(() => {});

/** Show a short confirmation. Outside a provider (an isolated component test) it does nothing. */
export const useToast = () => useContext(ToastContext);

const TONE_CLASS: Record<ToastTone, string> = {
  success: "border-success-line",
  info: "border-info-line",
  error: "border-danger-line",
};

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<ToastItem[]>([]);

  const dismiss = useCallback((id: number) => setToasts((all) => all.filter((t) => t.id !== id)), []);

  const show = useCallback(
    (message: string, tone: ToastTone = "success") => {
      const id = nextId++;
      setToasts((all) => [...all, { id, message, tone }]);
      setTimeout(() => dismiss(id), DISMISS_AFTER_MS);
    },
    [dismiss],
  );

  return (
    <ToastContext.Provider value={show}>
      {children}
      <div
        aria-live="polite"
        className="pointer-events-none fixed bottom-4 right-4 z-[60] flex w-full max-w-sm flex-col gap-2 px-4 sm:px-0"
      >
        {toasts.map((toast) => (
          <div
            key={toast.id}
            role="status"
            className={cx(
              "pointer-events-auto flex items-start gap-2.5 rounded-lg border bg-surface px-3.5 py-3 text-sm text-fg shadow-lg",
              TONE_CLASS[toast.tone],
            )}
          >
            {toast.tone === "success" && <CheckIcon className="mt-0.5 h-4 w-4 text-success-text" />}
            <span className="flex-1">{toast.message}</span>
            <button
              type="button"
              aria-label="Dismiss"
              onClick={() => dismiss(toast.id)}
              className="rounded p-0.5 text-subtle hover:text-fg focus:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            >
              <CloseIcon className="h-3.5 w-3.5" />
            </button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}
