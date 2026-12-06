import type { DocumentSummary } from "../../api/types";
import { TrashIcon } from "../../components/icons";
import { Badge, Button, Card } from "../../components/ui";
import { expiryInfo } from "../../lib/licence";
import { Link, paths, useRouter } from "../../lib/router";
import { formatDateTime, timeAgo } from "../../lib/time";
import { StatusChip, rowTitle } from "../documents/status";

// Name | Status | Expires | Uploaded | actions. On narrow screens each row stacks instead.
const COLUMNS =
  "md:grid md:grid-cols-[minmax(0,2.6fr)_minmax(0,1.2fr)_minmax(0,1.4fr)_minmax(0,1fr)_auto] md:items-center md:gap-4";

function Expires({ doc }: { doc: DocumentSummary }) {
  if (doc.kind === "needs_selection" || !doc.date_of_expiry) {
    return <span className="text-subtle">—</span>;
  }
  const info = expiryInfo(doc.date_of_expiry);
  return (
    <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
      <span className="tabular-nums text-fg">{doc.date_of_expiry}</span>
      {info.state === "expired" && <Badge tone="red">{info.badge}</Badge>}
      {info.state === "soon" && <Badge tone="amber">{info.badge}</Badge>}
    </span>
  );
}

function Row({ doc, onDelete }: { doc: DocumentSummary; onDelete: (doc: DocumentSummary) => void }) {
  const { navigate } = useRouter();
  const title = rowTitle(doc);
  const href = paths.licence(doc.id);

  return (
    <div
      role="row"
      onClick={(event) => {
        if (!event.defaultPrevented) navigate(href); // the whole row is a target, not just the name
      }}
      className={`relative flex cursor-pointer flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3 transition-colors hover:bg-surface-2 ${COLUMNS}`}
    >
      <div role="cell" className="flex min-w-0 basis-full items-center gap-3 pr-10 md:basis-auto md:pr-0">
        <img
          src={doc.image_url}
          alt=""
          loading="lazy"
          className="h-11 w-16 shrink-0 rounded-md bg-surface-2 object-cover ring-1 ring-line"
        />
        <div className="min-w-0">
          <Link
            to={href}
            className="block truncate font-medium text-fg hover:text-primary-text hover:underline focus:outline-none focus-visible:ring-2 focus-visible:ring-primary"
          >
            {title}
          </Link>
          <p className="truncate font-mono text-xs text-muted">
            {doc.kind === "needs_selection"
              ? "Choose which licence to read"
              : (doc.licence_number ?? "No number found")}
          </p>
        </div>
      </div>
      <div role="cell">
        <StatusChip doc={doc} />
      </div>
      <div role="cell" className="text-sm">
        <Expires doc={doc} />
      </div>
      <div role="cell" className="text-sm text-muted" title={formatDateTime(doc.created_at)}>
        {timeAgo(doc.created_at)}
      </div>
      <div role="cell" className="absolute right-3 top-3 md:static">
        <Button
          variant="ghost"
          aria-label={`Delete ${title}`}
          title="Delete"
          className="px-2.5 hover:!bg-danger-soft hover:!text-danger-text"
          onClick={(event) => {
            event.stopPropagation(); // do not also open the row
            onDelete(doc);
          }}
        >
          <TrashIcon />
        </Button>
      </div>
    </div>
  );
}

export function LicenceTable({
  docs,
  onDelete,
}: {
  docs: DocumentSummary[];
  onDelete: (doc: DocumentSummary) => void;
}) {
  return (
    <Card className="overflow-hidden">
      <div role="table" aria-label="Licences">
        <div
          role="row"
          className={`hidden border-b border-line bg-surface-2 px-4 py-2.5 text-xs font-medium uppercase tracking-wide text-muted ${COLUMNS}`}
        >
          <div role="columnheader">Licence</div>
          <div role="columnheader">Status</div>
          <div role="columnheader">Expires</div>
          <div role="columnheader">Uploaded</div>
          <div role="columnheader" className="w-10">
            <span className="sr-only">Actions</span>
          </div>
        </div>
        <div role="rowgroup" className="divide-y divide-line">
          {docs.map((doc) => (
            <Row key={doc.id} doc={doc} onDelete={onDelete} />
          ))}
        </div>
      </div>
    </Card>
  );
}
