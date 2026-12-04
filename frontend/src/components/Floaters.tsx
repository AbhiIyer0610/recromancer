import { useEffect, useRef, useState } from "react";
import { Bat, Ghost, GhostBoo, GhostWink } from "../art/HalloweenArt";
import { copy } from "../copy";
import { usePrefersReducedMotion } from "../motion";
import { type Floater, delayFor, nextSpawn } from "./floaterRules";

interface FloatersProps {
  /** Injected in tests. Defaults to Math.random. */
  random?: () => number;
  /** Called once each time a floating ghost is popped. App plays the chime (a no-op when sound is off). */
  onPop?: () => void;
}

/** How long a floater stays after its crossing should have ended, in milliseconds. */
const LINGER_MS = 500;
/** How long the "Boo!" label of a popped ghost stays, in milliseconds. */
export const BOO_MS = 700;

interface Boo {
  id: number;
  x: number;
  y: number;
}

/**
 * Ghosts and bats that drift across the window now and then. A ghost can be popped by clicking its
 * body (the one place where the pointer is on, set in styles.css); bats cannot. It is keyboard-inert
 * and aria-hidden. Nothing is rendered, and no timer runs, when the user prefers reduced motion.
 */
export function Floaters({ random, onPop }: FloatersProps) {
  const reducedMotion = usePrefersReducedMotion();
  return reducedMotion ? null : <FloaterField random={random ?? Math.random} onPop={onPop} />;
}

function FloaterField({ random, onPop }: { random: () => number; onPop: (() => void) | undefined }) {
  const [floaters, setFloaters] = useState<Floater[]>([]);
  const [boos, setBoos] = useState<Boo[]>([]);
  const layer = useRef<HTMLDivElement | null>(null);
  const active = useRef<Floater[]>([]);
  const labels = useRef<Boo[]>([]);
  const nextId = useRef(1);
  const nextBoo = useRef(1);
  const onPopRef = useRef(onPop);

  useEffect(() => {
    onPopRef.current = onPop;
  }, [onPop]);

  useEffect(() => {
    let spawnTimer: ReturnType<typeof setTimeout> | undefined;
    const removalTimers = new Map<number, ReturnType<typeof setTimeout>>();
    const booTimers = new Set<ReturnType<typeof setTimeout>>();
    const element = layer.current;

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
        removalTimers.set(
          floater.id,
          setTimeout(() => {
            removalTimers.delete(floater.id);
            active.current = active.current.filter((entry) => entry.id !== floater.id);
            setFloaters(active.current);
          }, floater.seconds * 1000 + LINGER_MS),
        );
      }
      schedule(result.delayMs);
    }

    function pop(id: number, rect: DOMRect): void {
      if (!active.current.some((entry) => entry.id === id)) {
        return;
      }
      const removal = removalTimers.get(id);
      if (removal !== undefined) {
        clearTimeout(removal);
        removalTimers.delete(id);
      }
      active.current = active.current.filter((entry) => entry.id !== id);
      setFloaters(active.current);
      const boo: Boo = { id: nextBoo.current, x: rect.left + rect.width / 2, y: rect.top };
      nextBoo.current += 1;
      labels.current = [...labels.current, boo];
      setBoos(labels.current);
      const timer = setTimeout(() => {
        booTimers.delete(timer);
        labels.current = labels.current.filter((entry) => entry.id !== boo.id);
        setBoos(labels.current);
      }, BOO_MS);
      booTimers.add(timer);
      onPopRef.current?.();
    }

    function onClick(event: MouseEvent): void {
      const target = event.target;
      if (!(target instanceof Element)) {
        return;
      }
      const ghost = target.closest<HTMLElement>(".floater[data-floater]");
      if (ghost === null) {
        return;
      }
      pop(Number(ghost.dataset.floater), ghost.getBoundingClientRect());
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
    element?.addEventListener("click", onClick);
    return () => {
      document.removeEventListener("visibilitychange", onVisibilityChange);
      element?.removeEventListener("click", onClick);
      if (spawnTimer !== undefined) {
        clearTimeout(spawnTimer);
      }
      for (const timer of removalTimers.values()) {
        clearTimeout(timer);
      }
      removalTimers.clear();
      for (const timer of booTimers) {
        clearTimeout(timer);
      }
      booTimers.clear();
    };
  }, [random]);

  return (
    <div className="floaters" aria-hidden="true" ref={layer}>
      {floaters.map((floater) => (
        <FloaterView key={floater.id} floater={floater} />
      ))}
      {boos.map((boo) => (
        <span key={boo.id} className="boo" style={{ left: boo.x, top: boo.y }}>
          {copy.boo}
        </span>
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
      <div className="floater" data-floater={floater.id} style={{ width: floater.width }}>
        <Art className="glow-ghost" />
      </div>
    </div>
  );
}
