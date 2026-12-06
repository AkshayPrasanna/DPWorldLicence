import { useEffect, useRef, useState } from "react";

import { ApiError } from "../../api/client";
import { useAsk, useChatHistory } from "../../api/hooks";
import type { Citation, Highlight } from "../../api/types";
import { Banner, Button, Spinner } from "../../components/ui";

const SUGGESTIONS = [
  "What is the licence expiry date?",
  "What vehicles is this person authorised to drive?",
  "What is the licence number?",
];

interface Props {
  documentId: string;
  onHighlight: (highlight: Highlight | null) => void;
}

function Sources({
  citations,
  onHighlight,
}: {
  citations: Citation[];
  onHighlight: (h: Highlight | null) => void;
}) {
  return (
    <div className="mt-2 flex flex-wrap items-center gap-1.5">
      <span className="text-xs text-muted">Source:</span>
      {citations.map((c) => (
        <button
          key={c.line_id}
          type="button"
          title="Show this line on the document"
          onClick={() => onHighlight({ boxes: [c.box], label: `Page ${c.page}` })}
          className="max-w-full truncate rounded-md border border-line-strong bg-surface px-2 py-0.5 text-xs text-fg hover:border-primary hover:bg-primary-soft"
        >
          “{c.quote}” · p.{c.page}
        </button>
      ))}
    </div>
  );
}

export function ChatPanel({ documentId, onHighlight }: Props) {
  const history = useChatHistory(documentId);
  const ask = useAsk(documentId);
  const [question, setQuestion] = useState("");
  const [pending, setPending] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const bottom = useRef<HTMLDivElement>(null);

  const messages = history.data ?? [];

  useEffect(() => {
    bottom.current?.scrollIntoView?.({ block: "end" });
  }, [messages.length, pending]);

  async function submit(text: string) {
    const q = text.trim();
    if (!q || ask.isPending) return;
    setError(null);
    setPending(q);
    setQuestion("");
    try {
      await ask.mutateAsync(q);
    } catch (e) {
      setQuestion(q); // keep what they typed so they can retry
      setError(e instanceof ApiError ? e.message : "Could not get an answer. Please try again.");
    } finally {
      setPending(null);
    }
  }

  return (
    <div className="flex h-full min-h-[24rem] flex-col gap-3">
      <div
        className="flex flex-1 flex-col gap-3 overflow-y-auto rounded-lg border border-line bg-surface p-3"
        aria-label="Conversation"
        aria-live="polite"
      >
        {history.isLoading && <Spinner label="Loading conversation…" />}
        {!history.isLoading && messages.length === 0 && !pending && (
          <div className="flex flex-col gap-2">
            <p className="text-sm text-muted">
              Ask anything about this licence. Answers come only from the document; if it does not
              say, you will be told so.
            </p>
            <div className="flex flex-wrap gap-2">
              {SUGGESTIONS.map((s) => (
                <Button key={s} onClick={() => void submit(s)}>
                  {s}
                </Button>
              ))}
            </div>
          </div>
        )}

        {messages.map((m) =>
          m.role === "user" ? (
            <div key={m.id} className="self-end rounded-2xl rounded-br-sm bg-primary px-3 py-2 text-sm text-primary-fg">
              {m.content}
            </div>
          ) : (
            <div
              key={m.id}
              className={
                "max-w-[95%] self-start rounded-2xl rounded-bl-sm border px-3 py-2 text-sm " +
                (m.found === false
                  ? "border-warn-line bg-warn-soft text-warn-text"
                  : "border-line bg-surface-2 text-fg")
              }
            >
              {m.found === false && (
                <p className="mb-1 text-xs font-semibold uppercase tracking-wide text-warn-text">
                  Not stated in the document
                </p>
              )}
              <p>{m.content}</p>
              {m.found && (m.citations?.length ?? 0) > 0 && (
                <Sources citations={m.citations ?? []} onHighlight={onHighlight} />
              )}
              {m.found && (m.citations?.length ?? 0) === 0 && (
                <p className="mt-1 text-xs text-muted">
                  Read from the image; no matching text line to point to.
                </p>
              )}
            </div>
          ),
        )}

        {pending && (
          <>
            <div className="self-end rounded-2xl rounded-br-sm bg-primary px-3 py-2 text-sm text-primary-fg">
              {pending}
            </div>
            <div className="self-start">
              <Spinner label="Looking at the document…" />
            </div>
          </>
        )}
        <div ref={bottom} />
      </div>

      {error && (
        <Banner tone="red" role="alert">
          {error}
        </Banner>
      )}

      <form
        className="flex items-end gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          void submit(question);
        }}
      >
        <label htmlFor="chat-question" className="sr-only">
          Ask a question about the document
        </label>
        <textarea
          id="chat-question"
          rows={2}
          maxLength={500}
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              void submit(question);
            }
          }}
          placeholder="e.g. What is the licence expiry date?"
          className="flex-1 resize-none rounded-md border border-line-strong px-2.5 py-1.5 text-sm shadow-sm focus:border-primary focus:outline-none focus:ring-1 focus:ring-primary"
        />
        <Button type="submit" variant="primary" disabled={!question.trim() || ask.isPending}>
          Ask
        </Button>
      </form>
    </div>
  );
}
