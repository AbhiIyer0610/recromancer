import { copy } from "../copy";

/** The footer line. In the Empty_State the Hero chip is the label instead (exactly one per view). */
export function ReconstructionLabel() {
  return <p className="foot">{copy.reconstructionLabel}</p>;
}
