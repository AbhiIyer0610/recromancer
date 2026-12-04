import { useEffect, useRef, useState } from "react";
import { Bat, Ghost, GhostBoo, GhostWink } from "../art/HalloweenArt";
import { usePrefersReducedMotion } from "../motion";
import { type Floater, delayFor, nextSpawn } from "./floaterRules";

interface FloatersProps {
  /** Injected in tests. Defaults to Math.random. */
  random?: () => number;
}

/** How long a floater stays after its crossing should have ended, in milliseconds. */
const LINGER_MS = 500;

/**
 * Ghosts and bats that drift across the window now and then. Nothing is rendered, and no timer
 * runs, when the user prefers reduced motion. Decoration only: aria-hidden, no pointer events.
 */
export function Floaters({ random }: FloatersProps) {
  const reducedMotion = usePrefersReducedMotion();
  return reducedMotion ? null : <FloaterField random={random ?? Math.random} />;
}

function FloaterField({ random }: { random: () => number }) {
  const [floaters, setFloaters] = useState<Floater[]>([]);
  const active = useRef<Floater[]>([]);
  const nextId = useRef(1);

  useEffect(() => {
    let spawnTimer: ReturnType<typeof setTimeout> | undefined;
    const removalTimers = new Set<ReturnType<typeof setTimeout>>();

    function schedule(delayMs: number): void {
      spawnTimer = setTimeout(spawn, delayMs);
    }

    function spawn(): void {
      spawnTimer = undefined;
      if (document.hidden) {
        // Paused: the visibilitychange handler starts the wait again when the page is shown.
        return;
      }
      const result = nextSpawn(active.current, random, nextId.current);
      const floater = result.floater;
      if (floater !== null) {
        nextId.current += 1;
        active.current = [...active.current, floater];
        setFloaters(active.current);
        const removal = setTimeout(() => {
          removalTimers.delete(removal);
          active.current = active.current.filter((entry) => entry.id !== floater.id);
          setFloaters(active.current);
        }, floater.seconds * 1000 + LINGER_MS);
        removalTimers.add(removal);
      }
      schedule(result.delayMs);
    }

    function onVisibilityChange(): void {
      if (document.hidden) {
        if (spawnTimer !== undefined) {
          clearTimeout(spawnTimer);
          spawnTimer = undefined;
        }
      } else if (spawnTimer === undefined) {
        schedule(delayFor(random));
      }
    }

    if (!document.hidden) {
      schedule(delayFor(random));
    }
    document.addEventListener("visibilitychange", onVisibilityChange);
    return () => {
      document.removeEventListener("visibilitychange", onVisibilityChange);
      if (spawnTimer !== undefined) {
        clearTimeout(spawnTimer);
      }
      for (const timer of removalTimers) {
        clearTimeout(timer);
      }
      removalTimers.clear();
    };
  }, [random]);

  return (
    <div className="floaters" aria-hidden="true">
      {floaters.map((floater) => (
        <FloaterView key={floater.id} floater={floater} />
      ))}
    </div>
  );
}

function FloaterView({ floater }: { floater: Floater }) {
  if (floater.kind === "bat") {
    return (
      <div
        className="bat"
        style={{
          top: `${floater.top}%`,
          width: floater.width,
          animationDuration: `${floater.seconds}s`,
          animationIterationCount: 1,
          animationFillMode: "forwards",
        }}
      >
        <Bat />
      </div>
    );
  }
  const Art = [Ghost, GhostBoo, GhostWink][floater.variant % 3] ?? Ghost;
  return (
    <div
      className={floater.variant % 2 === 1 ? "sail back" : "sail"}
      style={{ top: `${floater.top}%`, animationDuration: `${floater.seconds}s` }}
    >
      <div className="floater" style={{ width: floater.width }}>
        <Art className="glow-ghost" />
      </div>
    </div>
  );
}
