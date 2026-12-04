import { useId, type FormEvent, type Ref } from "react";
import { copy } from "../copy";

export const MAX_QUESTION_LENGTH = 1000;

interface QuestionBoxProps {
  value: string;
  onChange: (value: string) => void;
  /** Called with the trimmed question, only when it is valid and nothing is pending. */
  onSubmit: (question: string) => void;
  pending: boolean;
  inputRef?: Ref<HTMLInputElement>;
}

export function QuestionBox({ value, onChange, onSubmit, pending, inputRef }: QuestionBoxProps) {
  const inputId = useId();
  const counterId = useId();
  const trimmed = value.trim();
  const valid = trimmed.length >= 1 && trimmed.length <= MAX_QUESTION_LENGTH;

  function handleSubmit(event: FormEvent<HTMLFormElement>): void {
    event.preventDefault();
    if (pending || !valid) {
      return;
    }
    onSubmit(trimmed);
  }

  return (
    <form className="ask" onSubmit={handleSubmit}>
      <div className="field">
        <label htmlFor={inputId}>{copy.questionLabel}</label>
        <input
          id={inputId}
          ref={inputRef}
          type="text"
          value={value}
          maxLength={MAX_QUESTION_LENGTH}
          placeholder={copy.questionPlaceholder}
          autoComplete="off"
          aria-describedby={counterId}
          disabled={pending}
          onChange={(event) => {
            onChange(event.target.value);
          }}
        />
        <div id={counterId} className="count">
          {copy.counter(value.length, MAX_QUESTION_LENGTH)}
        </div>
      </div>
      <button type="submit" className="primary" disabled={pending || !valid}>
        {pending ? copy.loading : copy.submit}
      </button>
    </form>
  );
}
