import { useRef, useState } from "react";

import { UploadIcon } from "../../components/icons";
import { Banner, Spinner, cx } from "../../components/ui";

const ACCEPTED = ["image/jpeg", "image/png"];
const MAX_BYTES = 8 * 1024 * 1024;

interface Props {
  onFile: (file: File) => void;
  busy: boolean;
  /** An error from the server for the last attempt. */
  error?: string | null;
}

/** Quick client-side checks for a friendly message. The server re-checks everything. */
export function checkFile(file: File): string | null {
  if (!ACCEPTED.includes(file.type)) return "Please choose a JPG or PNG image of the licence.";
  if (file.size > MAX_BYTES) return "That file is larger than 8 MB. Please choose a smaller image.";
  return null;
}

export function UploadPanel({ onFile, busy, error }: Props) {
  const input = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const [localError, setLocalError] = useState<string | null>(null);

  function handle(file: File | undefined) {
    if (!file) return;
    const problem = checkFile(file);
    setLocalError(problem);
    if (!problem) onFile(file);
  }

  const shownError = localError ?? error;

  return (
    <div className="flex flex-col gap-4">
      <label
        htmlFor="licence-file"
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragging(false);
          handle(e.dataTransfer.files[0]);
        }}
        className={cx(
          "flex cursor-pointer flex-col items-center gap-2 rounded-xl border-2 border-dashed px-6 py-14 text-center transition-colors",
          dragging
            ? "border-primary bg-primary-soft"
            : "border-line-strong bg-surface shadow-sm hover:border-primary",
          busy && "pointer-events-none opacity-60",
        )}
      >
        <span className="mb-1 flex h-12 w-12 items-center justify-center rounded-full bg-primary-soft text-primary-text">
          <UploadIcon className="h-6 w-6" />
        </span>
        <span className="text-base font-medium text-fg">
          Drop a driving licence image here, or click to choose
        </span>
        <span className="text-sm text-muted">JPG or PNG, up to 8 MB</span>
        <input
          ref={input}
          id="licence-file"
          type="file"
          accept={ACCEPTED.join(",")}
          className="sr-only"
          disabled={busy}
          onChange={(e) => {
            handle(e.target.files?.[0]);
            e.target.value = ""; // allow re-selecting the same file after an error
          }}
        />
      </label>

      {busy && <Spinner label="Reading the licence… this usually takes 5–15 seconds." />}
      {shownError && !busy && (
        <Banner tone="red" role="alert">
          {shownError}
        </Banner>
      )}
    </div>
  );
}
