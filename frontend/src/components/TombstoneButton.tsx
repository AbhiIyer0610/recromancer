import type { Ref } from "react";

interface TombstoneButtonProps {
  epitaph: string;
  question: string;
  disabled: boolean;
  onPick: (question: string) => void;
  buttonRef?: Ref<HTMLButtonElement>;
}

/**
 * One example question as a gravestone. The epitaph is decoration and sits outside the button, so
 * the button's text and accessible name are exactly the question. The list item lifts on hover or
 * focus, so the epitaph moves with the stone.
 */
export function TombstoneButton({ epitaph, question, disabled, onPick, buttonRef }: TombstoneButtonProps) {
  return (
    <li className="stone-item">
      <span className="epi" aria-hidden="true">
        {epitaph}
      </span>
      <button
        type="button"
        ref={buttonRef}
        className="stone"
        disabled={disabled}
        onClick={() => {
          onPick(question);
        }}
      >
        {question}
      </button>
    </li>
  );
}
