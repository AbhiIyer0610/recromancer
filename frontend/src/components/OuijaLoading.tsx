import { useEffect, useState } from "react";
import { Ghost, GhostBoo, OuijaBoard } from "../art/HalloweenArt";
import { copy } from "../copy";

/** The joke under "Summoning..." is replaced this often. */
export const LINE_MS = 2000;

/**
 * The loading view: the kit's Ouija board (its CSS slides the planchette and creaks the board),
 * the visible text "Summoning...", one rotating funny line, and two ghosts that rise from the
 * bottom of the window. Everything except "Summoning..." is decoration and aria-hidden. There is
 * no role or aria-live here: the single LiveRegion handles announcements. The only timer is the
 * joke interval, which is cleared on unmount; the line is text, so it rotates under reduced
 * motion too.
 */
export function OuijaLoading() {
  const [lineIndex, setLineIndex] = useState(0);

  useEffect(() => {
    const id = setInterval(() => {
      setLineIndex((current) => (current + 1) % copy.loadingLines.length);
    }, LINE_MS);
    return () => {
      clearInterval(id);
    };
  }, []);

  return (
    <>
      <section className="stage">
        <OuijaBoard className="ouija" />
        <p className="say">{copy.loading}</p>
        <p className="joke" aria-hidden="true">
          {copy.loadingLines[lineIndex]}
        </p>
      </section>
      <div className="riser" aria-hidden="true">
        <Ghost className="glow-ghost" />
        <div className="bubble">{copy.riserBubble}</div>
      </div>
      <div className="riser two" aria-hidden="true">
        <GhostBoo className="glow-ghost" />
      </div>
    </>
  );
}
