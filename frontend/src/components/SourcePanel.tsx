import { useEffect, useId, useRef } from "react";
import type { Citation, EvidenceItem } from "../api/types";
import { copy } from "../copy";
import { formatDate } from "../text/format";
import { splitAtQuote } from "../text/highlight";

export type SourceState =
  | { status: "loading" }
  | { status: "loaded"; item: EvidenceItem }
  | { status: "failed" };

interface SourcePanelProps {
  /** 1-based citation number, for the heading. */
  number: number;
  citation: Citation;
  state: SourceState;
  onClose: () => void;
  onRetry: () => void;
}

export function SourcePanel({ number, citation, state, onClose, onRetry }: SourcePanelProps) {
  const headingId = useId();
  const headingRef = useRef<HTMLHeadingElement | null>(null);

  // Move focus into the panel when it appears so keyboard and screen-reader users reach it.
  useEffect(() => {
    headingRef.current?.focus();
  }, []);

  // Escape closes the panel. The listener exists only while the panel is mounted.
  useEffect(() => {
    function handleKeyDown(event: KeyboardEvent): void {
      if (event.key === "Escape") {
        onClose();
      }
    }
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [onClose]);

  return (
    <section className="card source-panel" aria-labelledby={headingId}>
      <div className="source-header">
        <h3 id={headingId} ref={headingRef} tabIndex={-1}>
          {copy.sourceHeading(number)}
        </h3>
        <button type="button" onClick={onClose}>
          {copy.close}
        </button>
      </div>
      {state.status === "loading" && <p className="source-loading">{copy.sourceLoading}</p>}
      {state.status === "failed" && (
        <div className="source-failed">
          <p>{copy.sourceFailed}</p>
          <button type="button" onClick={onRetry}>
            {copy.retry}
          </button>
        </div>
      )}
      {state.status === "loaded" && <LoadedSource item={state.item} quote={citation.quote} />}
    </section>
  );
}

function LoadedSource({ item, quote }: { item: EvidenceItem; quote: string }) {
  const split = splitAtQuote(item.body, quote);
  const location = item.url ?? item.path ?? "";
  return (
    <div className="source-loaded">
      <h4>{item.title}</h4>
      <p className="source-meta">
        <span className="badge">{item.kind}</span> <span>{item.author}</span>{" "}
        <time dateTime={item.timestamp}>{formatDate(item.timestamp)}</time>
      </p>
      <p className="source-location">
        <code>{location}</code>
      </p>
      {split === null && (
        <>
          <p className="source-quote-note">{copy.sourceQuoteNotFound}</p>
          <blockquote className="source-quote">{quote}</blockquote>
        </>
      )}
      <pre className="source-body">
        {split === null ? (
          item.body
        ) : (
          <>
            {split.before}
            <mark>{split.match}</mark>
            {split.after}
          </>
        )}
      </pre>
    </div>
  );
}
