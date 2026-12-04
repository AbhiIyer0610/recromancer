import { Fragment, useEffect, useId, useRef, useState } from "react";
import type { AskResponse, EvidenceItem } from "../api/types";
import { copy } from "../copy";
import { splitMarkers } from "../text/markers";
import { CitationList } from "./CitationList";
import { SourcePanel, type SourceState } from "./SourcePanel";

interface AnswerCardProps {
  response: AskResponse;
  loadEvidence: (itemId: string, signal: AbortSignal) => Promise<EvidenceItem>;
}

interface OpenSource {
  index: number;
  /** Changes on every user open (not on Retry) so the panel remounts and takes focus. */
  serial: number;
  state: SourceState;
}

export function AnswerCard({ response, loadEvidence }: AnswerCardProps) {
  const headingId = useId();
  const itemRefs = useRef<(HTMLLIElement | null)[]>([]);
  const openerRef = useRef<HTMLButtonElement | null>(null);
  const controllerRef = useRef<AbortController | null>(null);
  const openIndexRef = useRef<number | null>(null);
  const serialRef = useRef(0);
  const [open, setOpen] = useState<OpenSource | null>(null);
  const segments = splitMarkers(response.answer, response.citations.length);

  // Abort a pending evidence request when the card goes away (for example on a new question).
  useEffect(() => {
    return () => {
      controllerRef.current?.abort();
    };
  }, []);

  function load(index: number, serial: number): void {
    const citation = response.citations[index];
    if (citation === undefined) {
      return;
    }
    controllerRef.current?.abort();
    const controller = new AbortController();
    controllerRef.current = controller;
    openIndexRef.current = index;
    setOpen({ index, serial, state: { status: "loading" } });
    // A response whose controller was aborted (newer open, close, unmount) is ignored.
    loadEvidence(citation.item_id, controller.signal).then(
      (item) => {
        if (!controller.signal.aborted) {
          setOpen({ index, serial, state: { status: "loaded", item } });
        }
      },
      () => {
        if (!controller.signal.aborted) {
          setOpen({ index, serial, state: { status: "failed" } });
        }
      },
    );
  }

  function handleOpen(index: number, opener: HTMLButtonElement): void {
    openerRef.current = opener;
    serialRef.current += 1;
    load(index, serialRef.current);
  }

  function handleClose(): void {
    controllerRef.current?.abort();
    const index = openIndexRef.current;
    openIndexRef.current = null;
    setOpen(null);
    const opener = openerRef.current;
    if (opener?.isConnected === true) {
      opener.focus();
    } else if (index !== null) {
      itemRefs.current[index]?.focus();
    }
  }

  const openCitation = open === null ? undefined : response.citations[open.index];

  return (
    <>
      <article className="card answer-card" aria-labelledby={headingId}>
        <h2 id={headingId}>{copy.answerHeading}</h2>
        <p className="answer-text">
          {segments.map((segment, index) =>
            segment.type === "text" ? (
              <Fragment key={index}>{segment.text}</Fragment>
            ) : (
              <button
                key={index}
                type="button"
                className="marker"
                aria-label={copy.markerLabel(segment.n)}
                onClick={() => {
                  itemRefs.current[segment.n - 1]?.focus();
                }}
              >
                {segment.raw}
              </button>
            ),
          )}
        </p>
        <CitationList citations={response.citations} itemRefs={itemRefs} onOpen={handleOpen} />
        <p className="hint">{copy.answerHint}</p>
      </article>
      {open !== null && openCitation !== undefined && (
        <SourcePanel
          key={open.serial}
          number={open.index + 1}
          citation={openCitation}
          state={open.state}
          onClose={handleClose}
          onRetry={() => {
            load(open.index, open.serial);
          }}
        />
      )}
    </>
  );
}
