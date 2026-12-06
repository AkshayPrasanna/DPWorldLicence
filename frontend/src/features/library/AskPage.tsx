import { useEffect, useRef, useState } from "react";

import { ApiError } from "../../api/client";
import { useAskLibrary, useDocuments } from "../../api/hooks";
import type { LibraryAnswer } from "../../api/types";
import { ChatIcon } from "../../components/icons";
import { Badge, Banner, Button, Card, Spinner, buttonClass, cx } from "../../components/ui";
import { Link, paths } from "../../lib/router";

const SUGGESTIONS = [
  "Which licences have already expired?",
  "Which licences expire in the next 12 months?",
  "Who holds an HMV class?",
  "Which licences have blood group O+?",
];

interface Turn {
  id: number;
  question: string;
  answer?: LibraryAnswer;
  error?: string;
}

function coverage(info: LibraryAnswer["retrieval"]): { tone: "slate" | "amber"; text: string } | null {
  if (info.total === 0) return null;
  if (!info.complete) {
    // "Matches" only when a filter narrowed the library; otherwise they are simply licences.
    const noun = info.matching < info.total ? "matches" : "licences";
    return { tone: "amber", text: `Based on the ${info.shown} most relevant of ${info.matching} ${noun}` };
  }
  if (info.matching < info.total) {
    return { tone: "slate", text: `Searched ${info.matching} matching of ${info.total} licences` };
  }
  return { tone: "slate", text: `Searched all ${info.total} saved licence${info.total === 1 ? "" : "s"}` };
}

/** What the system did to find the answer, so nobody has to take "searched everything" on trust. */
function HowFound({ info }: { info: LibraryAnswer["retrieval"] }) {
  if (info.retrieved.length === 0 && info.filters.length === 0) return null;
  return (
    <details className="mt-3 text-xs text-muted">
      <summary className="cursor-pointer select-none font-medium text-muted hover:text-fg">
        How this was found
      </summary>
      <div className="mt-2 flex flex-col gap-2">
        <p>
          {info.semantic
            ? "Searched by meaning and by keyword, then ranked together."
            : "Searched by keyword only: the meaning-based search was unavailable."}
        </p>
        {info.filters.length > 0 && (
          <p>
            Filters applied exactly before searching:{" "}
            {info.filters.map((f) => (
              <span key={f} className="mr-1.5 rounded-md bg-surface-2 px-1.5 py-0.5 text-fg">
                {f}
              </span>
            ))}
          </p>
        )}
        {info.retrieved.length > 0 && (
          <ol className="flex flex-col gap-1" aria-label="Licences the answer was based on">
            {info.retrieved.map((r) => (
              <li key={r.document_id} className="flex flex-wrap items-center gap-x-2">
                <span className="w-5 text-right tabular-nums text-subtle">{r.rank}.</span>
                <Link to={paths.licence(r.document_id)} className="font-medium text-fg hover:underline">
                  {r.holder ?? "Unnamed"}
                </Link>
                <span className="text-subtle">{r.licence_number ?? "no number"}</span>
                <span className="text-subtle">
                  · {r.matched_by === "none" ? "listed, no match" : `matched by ${r.matched_by}`}
                  {r.similarity !== null && ` · similarity ${r.similarity.toFixed(2)}`}
                </span>
              </li>
            ))}
          </ol>
        )}
      </div>
    </details>
  );
}

const SOURCES_SHOWN = 3;

function Answer({ answer }: { answer: LibraryAnswer }) {
  const note = coverage(answer.retrieval);
  const [allSources, setAllSources] = useState(false);
  const sources = allSources ? answer.citations : answer.citations.slice(0, SOURCES_SHOWN);
  const hidden = answer.citations.length - SOURCES_SHOWN;
  return (
    <div
      className={cx(
        "max-w-[95%] self-start rounded-2xl rounded-bl-sm border px-4 py-3 text-sm",
        answer.found ? "border-line bg-surface text-fg" : "border-warn-line bg-warn-soft text-warn-text",
      )}
    >
      {!answer.found && (
        <p className="mb-1 text-xs font-semibold uppercase tracking-wide">Not stated in your saved licences</p>
      )}
      <p className="whitespace-pre-line">{answer.answer}</p>
      {answer.citations.length > 0 && (
        <div className="mt-2.5 flex flex-wrap items-center gap-1.5">
          <span className="text-xs text-muted">Sources:</span>
          {sources.map((c) => (
            <Link
              key={c.document_id}
              to={paths.licence(c.document_id)}
              title="Open this licence"
              className="max-w-full truncate rounded-md border border-line-strong bg-surface px-2 py-0.5 text-xs text-fg hover:border-primary hover:bg-primary-soft"
            >
              {c.holder ?? "Unnamed"} · {c.licence_number ?? "no number"}
            </Link>
          ))}
          {hidden > 0 && (
            <button
              type="button"
              onClick={() => setAllSources((v) => !v)}
              className="rounded-md px-1.5 py-0.5 text-xs font-medium text-primary-text hover:underline"
            >
              {allSources ? "Show fewer" : `+${hidden} more`}
            </button>
          )}
        </div>
      )}
      {note && (
        <div className="mt-2.5">
          <Badge tone={note.tone}>{note.text}</Badge>
        </div>
      )}
      <HowFound info={answer.retrieval} />
    </div>
  );
}

export function AskPage() {
  const documents = useDocuments();
  const ask = useAskLibrary();
  const [turns, setTurns] = useState<Turn[]>([]);
  const [question, setQuestion] = useState("");
  const [pending, setPending] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const nextId = useRef(1);
  const bottom = useRef<HTMLDivElement>(null);

  const saved = documents.data?.filter((d) => d.saved).length;
  const noSaved = saved === 0;

  useEffect(() => {
    bottom.current?.scrollIntoView?.({ block: "end" });
  }, [turns.length, pending]);

  async function submit(text: string) {
    const q = text.trim();
    if (!q || ask.isPending) return;
    setError(null);
    setPending(q);
    setQuestion("");
    try {
      const answer = await ask.mutateAsync(q);
      setTurns((t) => [...t, { id: nextId.current++, question: q, answer }]);
    } catch (e) {
      setQuestion(q); // keep what they typed so they can retry
      setError(e instanceof ApiError ? e.message : "Could not get an answer. Please try again.");
    } finally {
      setPending(null);
    }
  }

  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-5">
      <header>
        <h1 className="text-2xl font-semibold tracking-tight">Ask your licences</h1>
        <p className="mt-1 text-sm text-muted">
          Ask a question across everything you have saved, for example who holds a class or which
          licences are about to expire. Answers come only from your saved licences and say which
          ones they used.
          {saved !== undefined && saved > 0 && (
            <>
              {" "}
              <span className="text-fg">
                {saved} saved licence{saved === 1 ? "" : "s"} can be searched.
              </span>
            </>
          )}
        </p>
      </header>

      <div className="flex flex-col gap-4" aria-label="Conversation" aria-live="polite">
        {noSaved && turns.length === 0 && (
          <Card className="flex flex-col items-center gap-3 px-6 py-12 text-center">
            <span className="flex h-12 w-12 items-center justify-center rounded-full bg-primary-soft text-primary-text">
              <ChatIcon className="h-6 w-6" />
            </span>
            <div>
              <p className="font-medium text-fg">Nothing to search yet</p>
              <p className="mt-1 text-sm text-muted">
                Only saved licences are searched. Upload one, check the details and save it.
              </p>
            </div>
            <Link to={paths.upload} className={buttonClass("primary")}>
              Upload a licence
            </Link>
          </Card>
        )}

        {!noSaved && turns.length === 0 && !pending && (
          <div className="flex flex-wrap gap-2">
            {SUGGESTIONS.map((s) => (
              <Button key={s} onClick={() => void submit(s)}>
                {s}
              </Button>
            ))}
          </div>
        )}

        {turns.map((t) => (
          <div key={t.id} className="flex flex-col gap-2">
            <div className="self-end rounded-2xl rounded-br-sm bg-primary px-3.5 py-2 text-sm text-primary-fg">
              {t.question}
            </div>
            {t.answer && <Answer answer={t.answer} />}
          </div>
        ))}

        {pending && (
          <div className="flex flex-col gap-2">
            <div className="self-end rounded-2xl rounded-br-sm bg-primary px-3.5 py-2 text-sm text-primary-fg">
              {pending}
            </div>
            <div className="self-start">
              <Spinner label="Searching your licences…" />
            </div>
          </div>
        )}
        <div ref={bottom} />
      </div>

      {error && (
        <Banner tone="red" role="alert">
          {error}
        </Banner>
      )}

      <form
        className="sticky bottom-0 flex items-end gap-2 bg-bg pb-1 pt-2"
        onSubmit={(e) => {
          e.preventDefault();
          void submit(question);
        }}
      >
        <label htmlFor="library-question" className="sr-only">
          Ask a question about your saved licences
        </label>
        <textarea
          id="library-question"
          rows={2}
          maxLength={500}
          value={question}
          disabled={noSaved}
          onChange={(e) => setQuestion(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              void submit(question);
            }
          }}
          placeholder={noSaved ? "Save a licence to start asking" : "e.g. Which licences expire before 2030?"}
          className="flex-1 resize-none rounded-lg border border-line-strong bg-surface px-3 py-2 text-sm shadow-sm focus:border-primary focus:outline-none focus:ring-1 focus:ring-primary disabled:cursor-not-allowed disabled:opacity-60"
        />
        <Button type="submit" variant="primary" disabled={noSaved || !question.trim() || ask.isPending}>
          Ask
        </Button>
      </form>
    </div>
  );
}
