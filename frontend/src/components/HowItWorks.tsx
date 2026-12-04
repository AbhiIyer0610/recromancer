import { copy } from "../copy";
import { PanelFrame } from "./PanelFrame";

/** Four funny but accurate steps of how an answer is made. */
export function HowItWorks({ onBack }: { onBack: () => void }) {
  return (
    <PanelFrame title={copy.howTitle} onBack={onBack}>
      <ol className="steps">
        {copy.howSteps.map((step, index) => (
          <li key={step.title}>
            <span className="step-n" aria-hidden="true">
              {index + 1}
            </span>
            <div>
              <h2>{step.title}</h2>
              <p>{step.body}</p>
            </div>
          </li>
        ))}
      </ol>
    </PanelFrame>
  );
}
