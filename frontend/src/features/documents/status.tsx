import type { DocumentSummary } from "../../api/types";
import { Badge } from "../../components/ui";
import { timeLeft } from "../../lib/time";

export function rowTitle(doc: DocumentSummary): string {
  if (doc.full_name) return doc.full_name;
  return doc.kind === "needs_selection" ? "Several licences" : "Untitled licence";
}

/** What state a licence is in, and (for drafts) how long until it is removed. */
export function StatusChip({ doc }: { doc: DocumentSummary }) {
  if (doc.saved) return <Badge tone="green">Saved</Badge>;
  if (doc.kind === "needs_selection") return <Badge tone="blue">Pick a licence</Badge>;
  const left = doc.expires_at ? ` · ${timeLeft(doc.expires_at)}` : "";
  return doc.kind === "manual_entry" ? (
    <Badge tone="slate">Blank form{left}</Badge>
  ) : (
    <Badge tone="amber">Draft{left}</Badge>
  );
}
