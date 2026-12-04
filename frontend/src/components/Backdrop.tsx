import { useRef, useState } from "react";
import { createMotionLock } from "../ambience";
import { usePrefersReducedMotion } from "../motion";
import { useSpotlight } from "../spotlight";
import { useAmbience } from "../useAmbience";
import { Scenery } from "./Scenery";
import { Wisps } from "./Wisps";

interface Star {
  left: number;
  top: number;
  delay: number;
  size: number;
}

/** A small seeded generator, so the stars are the same on every render and in every test. */
function makeStars(count: number): Star[] {
  let seed = 20261203;
  const next = (): number => {
    seed = (seed * 16807) % 2147483647;
    return (seed - 1) / 2147483646;
  };
  return Array.from({ length: count }, () => ({
    left: Math.round(next() * 1000) / 10,
    top: Math.round(next() * 1000) / 10,
    delay: Math.round(next() * 40) / 10,
    size: next() < 0.2 ? 3 : 2,
  }));
}

const STARS = makeStars(60);

/**
 * The fixed stage behind the content: sky, stars, two fog layers, the spotlight and the scenery,
 * with the raven and the glowing eyes.
 * Decoration only: hidden from assistive technology, no pointer events, nothing focusable.
 */
interface BackdropProps {
  /** Injected in tests. Defaults to Math.random. */
  random?: () => number;
}

export function Backdrop({ random = Math.random }: BackdropProps) {
  const reducedMotion = usePrefersReducedMotion();
  // One lock for the whole page: only one of the raven, the eyes and the wisps moves at a time.
  const [lock] = useState(createMotionLock);
  const { turning, eyes } = useAmbience(!reducedMotion, lock, random);
  const spotlight = useRef<HTMLDivElement | null>(null);
  useSpotlight(spotlight, !reducedMotion);
  return (
    <div className="backdrop" aria-hidden="true">
      <div className="sky" />
      <div className="stars">
        {STARS.map((star, index) => (
          <i
            key={index}
            style={{
              left: `${star.left}%`,
              top: `${star.top}%`,
              width: star.size,
              height: star.size,
              animationDelay: `-${star.delay}s`,
            }}
          />
        ))}
      </div>
      <div className="fog" />
      <div className="fog two" />
      <div className="spotlight" ref={spotlight} />
      <Scenery turning={turning} eyes={eyes} />
      <Wisps lock={lock} />
    </div>
  );
}
