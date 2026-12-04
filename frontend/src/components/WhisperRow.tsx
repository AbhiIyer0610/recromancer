import { copy } from "../copy";

export type WhisperView = keyof typeof copy.whispers;

/** The friendly line under the Question_Box. It is guidance text, so it is not hidden. */
export function WhisperRow({ view }: { view: WhisperView }) {
  return <p className="whisper">{copy.whispers[view]}</p>;
}
