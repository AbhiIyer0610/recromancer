import { Ghost } from "../art/HalloweenArt";
import { copy } from "../copy";

/**
 * The big hero of the Empty_State: a large ghost, the one h1, the tagline and the
 * Reconstruction_Label chip. The chip is the label of this view, so the view has no footer label.
 */
export function Hero() {
  return (
    <section className="hero">
      <div className="hg">
        <Ghost className="glow-ghost" />
      </div>
      <div>
        <h1>
          <span>{copy.heroLine}</span> <em>{copy.heroName}</em>
        </h1>
        <p className="tagline">{copy.tagline}</p>
        <p className="intro">{copy.heroIntro}</p>
        <p className="chip">{copy.reconstructionLabel}</p>
      </div>
    </section>
  );
}
