import { copy } from "../copy";
import { PanelFrame } from "./PanelFrame";

/** What the record is, and that none of it is real. */
export function CaseFile({ onBack }: { onBack: () => void }) {
  return (
    <PanelFrame title={copy.caseTitle} onBack={onBack}>
      {copy.caseParagraphs.map((paragraph) => (
        <p key={paragraph}>{paragraph}</p>
      ))}
    </PanelFrame>
  );
}
