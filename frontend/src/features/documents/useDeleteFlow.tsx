import { useState } from "react";

import { ApiError } from "../../api/client";
import { useDeleteDocument } from "../../api/hooks";
import { ConfirmDialog } from "../../components/ConfirmDialog";
import { useToast } from "../../components/Toast";

/**
 * Delete with a confirmation dialog and a confirming toast. Used by the list and by the licence
 * page, so both behave identically. Render `dialog` somewhere in the page.
 */
export function useDeleteFlow(onDeleted?: (id: string) => void) {
  const remove = useDeleteDocument();
  const toast = useToast();
  const [pending, setPending] = useState<{ id: string; title: string } | null>(null);

  const ask = (id: string, title: string) => {
    remove.reset();
    setPending({ id, title });
  };

  const dialog = pending ? (
    <ConfirmDialog
      title="Delete this licence?"
      message={`“${pending.title}”, its image and everything extracted from it will be removed. This cannot be undone.`}
      confirmLabel="Delete"
      busy={remove.isPending}
      error={
        remove.isError
          ? remove.error instanceof ApiError
            ? remove.error.message
            : "Could not delete. Please try again."
          : null
      }
      onConfirm={() =>
        remove.mutate(pending.id, {
          onSuccess: () => {
            setPending(null);
            toast(`Deleted “${pending.title}”`);
            onDeleted?.(pending.id);
          },
        })
      }
      onCancel={() => setPending(null)}
    />
  ) : null;

  return { ask, dialog };
}
