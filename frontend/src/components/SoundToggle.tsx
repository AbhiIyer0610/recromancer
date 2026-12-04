import { useId } from "react";
import { copy } from "../copy";

interface SoundToggleProps {
  on: boolean;
  /** False when there is no AudioContext or the user prefers reduced motion. */
  supported: boolean;
  onToggle: () => void;
}

/**
 * Turns synthesised sound on or off. The visible text is also the accessible name and states the
 * current state ("Sound off" or "Sound on"), so there is no aria-pressed. When sound cannot work
 * the button is disabled and a hidden sentence explains why.
 */
export function SoundToggle({ on, supported, onToggle }: SoundToggleProps) {
  const hintId = useId();
  return (
    <>
      <button
        type="button"
        className="navbtn sound-toggle"
        disabled={!supported}
        aria-describedby={supported ? undefined : hintId}
        onClick={onToggle}
      >
        {on ? copy.soundOn : copy.soundOff}
      </button>
      {!supported && (
        <span id={hintId} className="visually-hidden">
          {copy.soundUnavailable}
        </span>
      )}
    </>
  );
}
