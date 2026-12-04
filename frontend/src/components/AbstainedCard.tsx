import { copy } from "../copy";

interface AbstainedCardProps {
  onTryExample: () => void;
  onAskAgain: () => void;
}

/** Fixed copy only. Nothing from the API response is shown here. */
export function AbstainedCard({ onTryExample, onAskAgain }: AbstainedCardProps) {
  return (
    <section className="card abstained-card">
      <p className="card-text">{copy.abstained}</p>
      <div className="card-actions">
        <button type="button" onClick={onTryExample}>
          {copy.abstainedExample}
        </button>
        <button type="button" onClick={onAskAgain}>
          {copy.abstainedAgain}
        </button>
      </div>
    </section>
  );
}
