import { ApiError } from "../api/client";
import { Banner, Button } from "./ui";

/** If this error says "that licence is already in your list", the licence it matched. */
export function duplicateOf(error: unknown): { message: string; id: string } | null {
  if (error instanceof ApiError && error.code.startsWith("DUPLICATE_") && error.existingId) {
    return { message: error.message, id: error.existingId };
  }
  return null;
}

/** Explains a duplicate and offers to open the licence that is already there. */
export function DuplicateNotice({
  duplicate,
  onOpen,
  openLabel = "Open it",
}: {
  duplicate: { message: string; id: string };
  onOpen: (id: string) => void;
  openLabel?: string;
}) {
  return (
    <Banner tone="amber" role="alert">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span>{duplicate.message}</span>
        <Button variant="secondary" onClick={() => onOpen(duplicate.id)}>
          {openLabel}
        </Button>
      </div>
    </Banner>
  );
}
