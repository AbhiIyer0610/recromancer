import { GhostWink } from "../art/HalloweenArt";
import { copy } from "../copy";

interface AbstainedCardProps {
  onTryExample: () => void;
  onAskAgain: () => void;
}

/**
 * Fixed copy only. Nothing from the API response is shown here. The winking ghost shrugs, and Rollback
 * adds one line after the fixed sentence.
 */
export function AbstainedCard({ onTryExample, onAskAgain }: AbstainedCardProps) {
  return (
    <section className="card abstained-card reaction-card">
      <div className="reaction-art" aria-hidden="true">
        <GhostWink className="glow-ghost" />
      </div>
      <div className="reaction-body">
        <p className="card-text">{copy.abstained}</p>
        <p className="aside">{copy.abstainedAside}</p>
        <div className="card-actions">
          <button type="button" onClick={onTryExample}>
            {copy.abstainedExample}
          </button>
          <button type="button" onClick={onAskAgain}>
            {copy.abstainedAgain}
          </button>
        </div>
      </div>
    </section>
  );
}
