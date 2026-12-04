import { useEffect, useId, useRef } from "react";
import { copy } from "../copy";
import { EXAMPLE_QUESTIONS } from "../examples";
import { TombstoneButton } from "./TombstoneButton";

interface EmptyStateProps {
  onPickExample: (question: string) => void;
  disabled: boolean;
  /** Move focus to the first example when this view mounts (after "Try an example"). */
  focusFirstExample?: boolean;
}

/** The four gravestones. The Hero above them (rendered by App) carries the h1 and the label. */
export function EmptyState({ onPickExample, disabled, focusFirstExample = false }: EmptyStateProps) {
  const headingId = useId();
  const firstRef = useRef<HTMLButtonElement | null>(null);

  useEffect(() => {
    if (focusFirstExample) {
      firstRef.current?.focus();
    }
  }, [focusFirstExample]);

  return (
    <section className="empty-state">
      <h2 id={headingId} className="stones-title">
        {copy.examplesHeading}
      </h2>
      <ul className="stones" aria-labelledby={headingId}>
        {EXAMPLE_QUESTIONS.map((question, index) => (
          <TombstoneButton
            key={question}
            epitaph={copy.epitaphs[index] ?? ""}
            question={question}
            disabled={disabled}
            onPick={onPickExample}
            buttonRef={index === 0 ? firstRef : undefined}
          />
        ))}
      </ul>
    </section>
  );
}
