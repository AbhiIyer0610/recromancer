import { useEffect, useId, useRef, type ReactNode } from "react";
import { copy } from "../copy";

interface PanelFrameProps {
  title: string;
  children: ReactNode;
  onBack: () => void;
}

/** A page of its own: the one h1 of the view (focused when it opens), the content, a Back button. */
export function PanelFrame({ title, children, onBack }: PanelFrameProps) {
  const headingId = useId();
  const headingRef = useRef<HTMLHeadingElement | null>(null);

  useEffect(() => {
    headingRef.current?.focus();
  }, []);

  return (
    <section className="card panel" aria-labelledby={headingId}>
      <h1 id={headingId} ref={headingRef} tabIndex={-1}>
        {title}
      </h1>
      {children}
      <div className="card-actions">
        <button type="button" onClick={onBack}>
          {copy.back}
        </button>
      </div>
    </section>
  );
}
