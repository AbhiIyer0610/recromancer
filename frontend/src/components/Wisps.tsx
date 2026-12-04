import { useEffect, useRef, useState } from "react";
import { type MotionLock, WISP_LIFE_MS, WISP_MAX } from "../ambience";
import { usePrefersReducedMotion } from "../motion";

/** No wisps are drawn while the pointer is over the question box, a button, a link or the answer card. */
export const WISP_BLOCKED = ".ask, button, a, input, label, .answer-card";

interface Wisp {
  id: number;
  x: number;
  y: number;
}

interface WispsProps {
  /** Shared with the raven and the eyes: only one of the three moves at a time. */
  lock: MotionLock;
}

/**
 * A short trail of fading wisps behind the pointer. At most one wisp per animation frame, at most
 * WISP_MAX alive, each removed after WISP_LIFE_MS. Nothing is rendered, and no listener is set, when
 * the user prefers reduced motion. Decoration only: aria-hidden, no pointer events.
 */
export function Wisps({ lock }: WispsProps) {
  const reducedMotion = usePrefersReducedMotion();
  return reducedMotion ? null : <WispField lock={lock} />;
}

function WispField({ lock }: WispsProps) {
  const [wisps, setWisps] = useState<Wisp[]>([]);
  const alive = useRef<Wisp[]>([]);
  const nextId = useRef(1);

  useEffect(() => {
    const timers = new Set<ReturnType<typeof setTimeout>>();
    let frame = 0;
    let x = 0;
    let y = 0;
    let target: EventTarget | null = null;

    function spawn(): void {
      frame = 0;
      if (alive.current.length >= WISP_MAX) {
        return;
      }
      if (target instanceof Element && target.closest(WISP_BLOCKED) !== null) {
        return;
      }
      if (!lock.acquire("wisps")) {
        return;
      }
      const wisp: Wisp = { id: nextId.current, x, y };
      nextId.current += 1;
      alive.current = [...alive.current, wisp];
      setWisps(alive.current);
      const timer = setTimeout(() => {
        timers.delete(timer);
        alive.current = alive.current.filter((entry) => entry.id !== wisp.id);
        setWisps(alive.current);
        if (alive.current.length === 0) {
          lock.release("wisps");
        }
      }, WISP_LIFE_MS);
      timers.add(timer);
    }

    function onMove(event: PointerEvent): void {
      x = event.clientX;
      y = event.clientY;
      target = event.target;
      if (frame === 0) {
        frame = window.requestAnimationFrame(spawn);
      }
    }

    window.addEventListener("pointermove", onMove, { passive: true });
    return () => {
      window.removeEventListener("pointermove", onMove);
      if (frame !== 0) {
        window.cancelAnimationFrame(frame);
      }
      for (const timer of timers) {
        clearTimeout(timer);
      }
      timers.clear();
      lock.release("wisps");
    };
  }, [lock]);

  return (
    <div className="wisps" aria-hidden="true">
      {wisps.map((wisp) => (
        <span key={wisp.id} className="wisp" style={{ left: wisp.x, top: wisp.y }} />
      ))}
    </div>
  );
}
