import { type ReactNode, useState } from "react";

import { useDocuments } from "../../api/hooks";
import type { DocumentSummary } from "../../api/types";
import { CardIcon, PlusIcon, SearchIcon } from "../../components/icons";
import { Banner, Button, Card, buttonClass, cx } from "../../components/ui";
import { expiryInfo } from "../../lib/licence";
import { Link, paths } from "../../lib/router";
import { rowTitle } from "../documents/status";
import { useDeleteFlow } from "../documents/useDeleteFlow";
import { LicenceTable } from "./LicenceTable";

type Filter = "all" | "draft" | "saved";

const normalise = (text: string) => text.toLowerCase().replace(/[^a-z0-9]/g, "");

function matchesQuery(doc: DocumentSummary, query: string): boolean {
  const q = normalise(query);
  return !q || normalise(`${doc.full_name ?? ""}${doc.licence_number ?? ""}`).includes(q);
}

function matchesFilter(doc: DocumentSummary, filter: Filter): boolean {
  return filter === "all" || (filter === "saved" ? doc.saved : !doc.saved);
}

function Stat({ label, value, hint, tone }: { label: string; value: number; hint: string; tone?: "warn" }) {
  return (
    <Card className="px-4 py-3.5">
      <p className="text-xs font-medium uppercase tracking-wide text-muted">{label}</p>
      <p
        className={cx(
          "mt-1 text-2xl font-semibold tabular-nums tracking-tight",
          tone === "warn" && value > 0 ? "text-warn-text" : "text-fg",
        )}
      >
        {value}
      </p>
      <p className="mt-0.5 text-xs text-subtle">{hint}</p>
    </Card>
  );
}

function EmptyState({ title, text, action }: { title: string; text: string; action?: ReactNode }) {
  return (
    <Card className="flex flex-col items-center gap-3 px-6 py-14 text-center">
      <span className="flex h-12 w-12 items-center justify-center rounded-full bg-primary-soft text-primary-text">
        <CardIcon className="h-6 w-6" />
      </span>
      <div>
        <p className="font-medium text-fg">{title}</p>
        <p className="mt-1 text-sm text-muted">{text}</p>
      </div>
      {action}
    </Card>
  );
}

const FILTERS: [Filter, string][] = [
  ["all", "All"],
  ["draft", "Drafts"],
  ["saved", "Saved"],
];

export function HomePage() {
  const documents = useDocuments();
  const del = useDeleteFlow();
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState<Filter>("all");

  const docs = documents.data ?? [];
  const counts: Record<Filter, number> = {
    all: docs.length,
    draft: docs.filter((d) => !d.saved).length,
    saved: docs.filter((d) => d.saved).length,
  };
  const needAttention = docs.filter((d) => {
    const { state } = expiryInfo(d.date_of_expiry);
    return state === "expired" || state === "soon";
  }).length;
  const visible = docs.filter((d) => matchesFilter(d, filter) && matchesQuery(d, query));

  return (
    <div className="flex flex-col gap-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Licences</h1>
          <p className="mt-1 text-sm text-muted">
            Everything you have uploaded. Open a licence to review it, edit it or ask it questions.
          </p>
        </div>
        <Link to={paths.upload} className={buttonClass("primary")}>
          <PlusIcon /> Upload licence
        </Link>
      </header>

      {documents.isError && (
        <Banner tone="red" role="alert">
          <div className="flex items-center justify-between gap-3">
            <span>Could not load your licences.</span>
            <Button onClick={() => void documents.refetch()}>Try again</Button>
          </div>
        </Banner>
      )}

      {documents.isLoading && (
        <div role="status" aria-label="Loading licences" className="flex flex-col gap-2">
          {[0, 1, 2].map((i) => (
            <div key={i} className="h-16 animate-pulse rounded-xl bg-surface-2" />
          ))}
        </div>
      )}

      {documents.isSuccess && docs.length === 0 && (
        <EmptyState
          title="No licences yet"
          text="Upload a photo or scan of a driving licence and it will appear here."
          action={
            <Link to={paths.upload} className={buttonClass("primary")}>
              <PlusIcon /> Upload your first licence
            </Link>
          }
        />
      )}

      {docs.length > 0 && (
        <>
          <section aria-label="Summary" className="grid grid-cols-2 gap-3 xl:grid-cols-4">
            <Stat label="Total" value={counts.all} hint="Licences uploaded" />
            <Stat label="Saved" value={counts.saved} hint="Kept until you delete them" />
            <Stat label="Drafts" value={counts.draft} hint="Removed if not saved" />
            <Stat
              label="Needs attention"
              value={needAttention}
              hint="Expired or expiring within 90 days"
              tone="warn"
            />
          </section>

          <div className="flex flex-wrap items-center gap-3">
            <div className="relative min-w-56 flex-1 sm:max-w-sm">
              <label htmlFor="licence-search" className="sr-only">
                Search licences
              </label>
              <SearchIcon className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-subtle" />
              <input
                id="licence-search"
                type="search"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder="Search by name or number"
                className="w-full rounded-lg border border-line-strong bg-surface py-2 pl-9 pr-3 text-sm text-fg placeholder:text-subtle focus:border-primary focus:outline-none focus:ring-1 focus:ring-primary"
              />
            </div>
            <div role="group" aria-label="Filter by status" className="inline-flex rounded-lg border border-line-strong bg-surface p-0.5">
              {FILTERS.map(([key, label]) => (
                <button
                  key={key}
                  type="button"
                  aria-pressed={filter === key}
                  onClick={() => setFilter(key)}
                  className={cx(
                    "rounded-md px-3 py-1.5 text-sm font-medium transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                    filter === key ? "bg-primary-soft text-primary-text" : "text-muted hover:text-fg",
                  )}
                >
                  {label} <span className="tabular-nums opacity-70">{counts[key]}</span>
                </button>
              ))}
            </div>
          </div>

          {visible.length > 0 ? (
            <LicenceTable docs={visible} onDelete={(doc) => del.ask(doc.id, rowTitle(doc))} />
          ) : (
            <EmptyState
              title="No licences match"
              text="Try a different name or number, or clear the filters."
              action={
                <Button
                  onClick={() => {
                    setQuery("");
                    setFilter("all");
                  }}
                >
                  Clear filters
                </Button>
              }
            />
          )}
        </>
      )}

      {del.dialog}
    </div>
  );
}
