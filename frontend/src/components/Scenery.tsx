import {
  Candle,
  Cauldron,
  Cobweb,
  DeadTree,
  Eyes,
  Moon,
  Pumpkin,
  Raven,
  Spider,
  Tombstone,
} from "../art/HalloweenArt";
import type { EyeSpot } from "../ambience";

interface SceneryProps {
  /** True while the raven turns its head. */
  turning?: boolean;
  /** Where a pair of glowing eyes shows, or null. */
  eyes?: EyeSpot | null;
}

/**
 * The fixed art at the sides and corners of the window, as in the visual target. The pieces with
 * the class `rail` are hidden below 1100 px by halloween.css. The raven sits on the tree and the
 * eyes in a gap between items. Decoration only: the layer is aria-hidden through Backdrop and
 * ignores the pointer.
 */
export function Scenery({ turning = false, eyes = null }: SceneryProps) {
  return (
    <div className="scenery">
      <div className="moon glow-moon">
        <Moon />
      </div>
      <div className="web-tl">
        <Cobweb />
      </div>
      <div className="web-tr">
        <Cobweb />
      </div>
      <div className="rail tree">
        <DeadTree />
        <div className="raven">
          <Raven className={turning ? "turning" : ""} />
        </div>
      </div>
      <div className="rail stone-b">
        <Tombstone />
      </div>
      <div className="rail stone-a">
        <Tombstone />
      </div>
      <div className="rail stone-c">
        <Tombstone />
      </div>
      <div className="rail pump-a glow-orange">
        <Pumpkin />
      </div>
      <div className="rail pump-b glow-orange">
        <Pumpkin />
      </div>
      <div className="rail candle-a glow-orange">
        <Candle />
      </div>
      <div className="rail candle-b glow-orange">
        <Candle />
      </div>
      <div className="rail cauldron-a glow-mint">
        <Cauldron />
      </div>
      <div className="spider-wrap" style={{ left: "23%" }}>
        <Spider />
      </div>
      <div className="spider-wrap" style={{ left: "84%", animationDelay: "-3s", animationDuration: "8s" }}>
        <Spider />
      </div>
      {eyes !== null && (
        <div className="rail eyes glow-orange" style={{ left: eyes.left, top: eyes.top }}>
          <Eyes />
        </div>
      )}
    </div>
  );
}
