import { usePrefersReducedMotion } from "../motion";

/**
 * A thin, low band of mist that drifts under the answer card. App renders it only while an answer
 * is shown. Nothing when the user prefers reduced motion. Decoration only: aria-hidden, no pointer events.
 */
export function Mist() {
  const reducedMotion = usePrefersReducedMotion();
  return reducedMotion ? null : <div className="mist" aria-hidden="true" />;
}
