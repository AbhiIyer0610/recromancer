import { copy } from "../copy";

/** No role or aria-live here: the single LiveRegion handles announcements. */
export function LoadingState() {
  return <p className="loading">{copy.loading}</p>;
}
