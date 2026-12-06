import { useState } from "react";

import { ApiError } from "../../api/client";
import { useDocument, useSelectLicence } from "../../api/hooks";
import type { DocumentState, Highlight } from "../../api/types";
import { Breadcrumb } from "../../components/Breadcrumb";
import { DuplicateNotice, duplicateOf } from "../../components/DuplicateNotice";
import { ArrowLeftIcon, TrashIcon } from "../../components/icons";
import { Badge, Banner, Button, Spinner, buttonClass, cx } from "../../components/ui";
import { errorText } from "../../lib/errors";
import { expiryInfo } from "../../lib/licence";
import { Link, paths, useRouter } from "../../lib/router";
import { formatDateTime } from "../../lib/time";
import { ChatPanel } from "../chat/ChatPanel";
import { useDeleteFlow } from "../documents/useDeleteFlow";
import { LicenceForm } from "../form/LicenceForm";
import { DocumentViewer } from "../viewer/DocumentViewer";

type Tab = "data" | "chat";

function stateTitle(state: DocumentState): string {
  if (state.outcome === "multiple_licences") return "Several licences found";
  return (
    state.saved_values?.full_name || state.extraction?.licence.full_name.value || "Untitled licence"
  );
}

export function LicencePage({ id }: { id: string }) {
  const { navigate } = useRouter();
  const doc = useDocument(id);
  const del = useDeleteFlow(() => navigate(paths.home));

  if (doc.isLoading) return <Spinner label="Loading licence…" />;

  if (doc.isError || !doc.data) {
    const gone = doc.error instanceof ApiError && doc.error.status === 404;
    return (
      <div className="mx-auto flex max-w-md flex-col items-start gap-3 pt-6">
        <Banner tone={gone ? "amber" : "red"} role="alert">
          {gone
            ? "This licence is no longer available. Unsaved drafts are removed automatically."
            : errorText(doc.error)}
        </Banner>
        <Link to={paths.home} className={buttonClass("primary")}>
          Back to all licences
        </Link>
      </div>
    );
  }

  const state = doc.data;
  const title = stateTitle(state);

  return (
    <div className="flex flex-col gap-6">
      <Header state={state} title={title} onDelete={() => del.ask(state.document.id, title)} />
      {state.notice && (
        <Banner tone="amber" role="status">
          {state.notice}
        </Banner>
      )}
      {state.outcome === "multiple_licences" ? <Picker state={state} /> : <Workspace state={state} />}
      {del.dialog}
    </div>
  );
}

function Header({
  state,
  title,
  onDelete,
}: {
  state: DocumentState;
  title: string;
  onDelete: () => void;
}) {
  const { document: d } = state;
  const number = state.saved_values?.licence_number ?? state.extraction?.licence.licence_number.value;
  const expiry = expiryInfo(
    state.saved_values?.date_of_expiry ?? state.extraction?.licence.date_of_expiry.value,
  );

  return (
    <header className="flex flex-wrap items-start justify-between gap-4">
      <div className="min-w-0 space-y-2">
        <Breadcrumb current="Details" />
        <h1 className="truncate text-2xl font-semibold tracking-tight">{title}</h1>
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5 text-sm text-muted">
          {d.saved ? (
            <Badge tone="green">Saved</Badge>
          ) : state.outcome === "multiple_licences" ? (
            <Badge tone="blue">Pick a licence</Badge>
          ) : (
            <Badge tone="amber" title="Removed automatically unless you save it">
              Draft
            </Badge>
          )}
          {expiry.state === "expired" && <Badge tone="red">{expiry.badge}</Badge>}
          {expiry.state === "soon" && <Badge tone="amber">{expiry.badge}</Badge>}
          {number && <span className="font-mono text-xs text-fg">{number}</span>}
          <span>Uploaded {formatDateTime(d.created_at)}</span>
        </div>
        {d.parent_id && (
          <Link
            to={paths.licence(d.parent_id)}
            className="inline-flex items-center gap-1 text-xs font-medium text-primary-text hover:underline"
          >
            <ArrowLeftIcon className="h-3.5 w-3.5" /> Choose a different licence
          </Link>
        )}
      </div>
      <Button variant="danger" onClick={onDelete}>
        <TrashIcon /> Delete
      </Button>
    </header>
  );
}

/** The upload held several licences: show the image and let the user click the one they want. */
function Picker({ state }: { state: DocumentState }) {
  const { navigate } = useRouter();
  const select = useSelectLicence(state.document.id, (child) =>
    navigate(paths.licence(child.document.id)),
  );
  const duplicate = duplicateOf(select.error);
  const count = state.candidates?.length ?? 0;

  return (
    <div className="mx-auto flex w-full max-w-3xl flex-col gap-3">
      <Banner tone="blue" role="status">
        We found {count} licences in this image. Click the one you want to read.
      </Banner>
      {duplicate && (
        <DuplicateNotice
          duplicate={duplicate}
          onOpen={(id) => navigate(paths.licence(id))}
          openLabel="Open it"
        />
      )}
      {select.isError && !duplicate && (
        <Banner tone="red" role="alert">
          {errorText(select.error)}
        </Banner>
      )}
      {select.isPending && <Spinner label="Reading the selected licence…" />}
      <DocumentViewer
        src={state.document.image_url}
        alt="Uploaded image containing several licences"
        candidates={state.candidates ?? []}
        onSelectCandidate={(i) => {
          select.reset();
          select.mutate(i);
        }}
        disabled={select.isPending}
      />
    </div>
  );
}

function Workspace({ state }: { state: DocumentState }) {
  const { navigate } = useRouter();
  const [tab, setTab] = useState<Tab>("data");
  const [highlight, setHighlight] = useState<Highlight | null>(null);
  const { document: d, extraction } = state;

  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <div className="lg:sticky lg:top-0 lg:self-start">
        <DocumentViewer src={d.image_url} alt="Uploaded driving licence" highlight={highlight} />
      </div>

      <div className="flex min-w-0 flex-col gap-4">
        <div role="tablist" aria-label="Details" className="flex gap-1 border-b border-line">
          {(
            [
              ["data", "Extracted data"],
              ["chat", "Ask the document"],
            ] as const
          ).map(([key, label]) => (
            <button
              key={key}
              role="tab"
              type="button"
              id={`tab-${key}`}
              aria-selected={tab === key}
              aria-controls={`panel-${key}`}
              onClick={() => {
                setTab(key);
                setHighlight(null);
              }}
              className={cx(
                "-mb-px border-b-2 px-3 py-2 text-sm font-medium focus:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                tab === key
                  ? "border-primary text-primary-text"
                  : "border-transparent text-muted hover:text-fg",
              )}
            >
              {label}
            </button>
          ))}
        </div>

        <div role="tabpanel" id={`panel-${tab}`} aria-labelledby={`tab-${tab}`}>
          {tab === "data" && extraction && (
            <LicenceForm
              key={d.id}
              documentId={d.id}
              extraction={extraction}
              savedValues={state.saved_values}
              onHighlight={setHighlight}
              nav={{
                onBackToList: () => navigate(paths.home),
                onUploadAnother: () => navigate(paths.upload),
                onOpenLicence: (id) => navigate(paths.licence(id)),
              }}
            />
          )}
          {tab === "chat" && <ChatPanel documentId={d.id} onHighlight={setHighlight} />}
        </div>
      </div>
    </div>
  );
}
