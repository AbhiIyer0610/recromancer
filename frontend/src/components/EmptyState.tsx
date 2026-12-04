import { useEffect, useId, useRef } from "react";
import { copy } from "../copy";
import { EXAMPLE_QUESTIONS } from "../examples";
import { ReconstructionLabel } from "./ReconstructionLabel";

interface EmptyStateProps {
  onPickExample: (question: string) => void;
  disabled: boolean;
  /** Move focus to the first example when this view mounts (after "Try an example"). */
  focusFirstExample?: boolean;
}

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
      <p className="tagline">{copy.tagline}</p>
      <p className="intro">{copy.intro}</p>
      <h2 id={headingId} className="examples-heading">
        {copy.examplesHeading}
      </h2>
      <ul className="examples" aria-labelledby={headingId}>
        {EXAMPLE_QUESTIONS.map((question, index) => (
          <li key={question}>
            <button
              type="button"
              ref={index === 0 ? firstRef : undefined}
              disabled={disabled}
              onClick={() => {
                onPickExample(question);
              }}
            >
              {question}
            </button>
          </li>
        ))}
      </ul>
      <ReconstructionLabel />
    </section>
  );
}
