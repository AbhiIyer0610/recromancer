import type { RefObject } from "react";
import type { Citation } from "../api/types";
import { copy } from "../copy";
import { formatDate } from "../text/format";

interface CitationListProps {
  citations: readonly Citation[];
  /** Filled with one element per entry so a marker can move focus to it. */
  itemRefs: RefObject<(HTMLLIElement | null)[]>;
  onOpen: (index: number, opener: HTMLButtonElement) => void;
}

export function CitationList({ citations, itemRefs, onOpen }: CitationListProps) {
  return (
    <ol className="citation-list" aria-label={copy.citationsLabel}>
      {citations.map((citation, index) => {
        const n = index + 1;
        return (
          <li
            key={`${citation.chunk_id}-${n}`}
            id={`citation-${n}`}
            className="cite"
            tabIndex={-1}
            ref={(element) => {
              itemRefs.current[index] = element;
            }}
          >
            <div className="seal" aria-hidden="true">
              {n}
            </div>
            <div className="citation-body">
              <p className="meta">
                <span className="badge">{citation.kind}</span>
                <span className="citation-author">{citation.author}</span> &middot;{" "}
                <time dateTime={citation.timestamp}>{formatDate(citation.timestamp)}</time>
              </p>
              <blockquote className="citation-quote">{citation.quote}</blockquote>
              <button
                type="button"
                onClick={(event) => {
                  onOpen(index, event.currentTarget);
                }}
              >
                {copy.openSource(n)}
              </button>
            </div>
          </li>
        );
      })}
    </ol>
  );
}
