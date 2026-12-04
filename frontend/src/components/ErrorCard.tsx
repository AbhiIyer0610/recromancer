import { Candle, Ghost } from "../art/HalloweenArt";
import { copy } from "../copy";

interface ErrorCardProps {
  onRetry: () => void;
}

/** Fixed copy only. No error text, status code or request id is ever shown. */
export function ErrorCard({ onRetry }: ErrorCardProps) {
  return (
    <section className="card error-card reaction-card">
      <div className="reaction-art pair" aria-hidden="true">
        <Ghost className="glow-ghost" />
        <div className="toppled">
          <Candle className="glow-orange" />
        </div>
      </div>
      <div className="reaction-body">
        <p className="card-text">{copy.error}</p>
        <div className="card-actions">
          <button type="button" onClick={onRetry}>
            {copy.retry}
          </button>
        </div>
      </div>
    </section>
  );
}
