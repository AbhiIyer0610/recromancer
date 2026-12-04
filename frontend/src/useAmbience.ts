import { useEffect, useState } from "react";
import {
  BLINK_MS,
  EYES_MAX_MS,
  EYES_MIN_MS,
  EYE_SPOTS,
  type EyeSpot,
  type MotionLock,
  RAVEN_MAX_MS,
  RAVEN_MIN_MS,
  RETRY_MS,
  TURN_MS,
  delayBetween,
  pickEyeSpot,
} from "./ambience";

interface Ambience {
  /** True while the raven turns its head. */
  turning: boolean;
  /** Where a pair of eyes is showing, or null. */
  eyes: EyeSpot | null;
}

/**
 * Times the raven's head turn and the glowing eyes. Each waits a random time, takes the shared motion
 * lock for as long as it moves (and tries again every second when something else holds it), then
 * waits again. Nothing is scheduled when `enabled` is false. Every timer is cleared on cleanup.
 */
export function useAmbience(enabled: boolean, lock: MotionLock, random: () => number): Ambience {
  const [turning, setTurning] = useState(false);
  const [eyes, setEyes] = useState<EyeSpot | null>(null);

  useEffect(() => {
    if (!enabled) {
      return undefined;
    }
    const timers = new Set<ReturnType<typeof setTimeout>>();
    let lastSpot: number | null = null;

    function later(action: () => void, ms: number): void {
      const timer = setTimeout(() => {
        timers.delete(timer);
        action();
      }, ms);
      timers.add(timer);
    }

    function runRaven(): void {
      if (!lock.acquire("raven")) {
        later(runRaven, RETRY_MS);
        return;
      }
      setTurning(true);
      later(() => {
        setTurning(false);
        lock.release("raven");
        later(runRaven, delayBetween(random, RAVEN_MIN_MS, RAVEN_MAX_MS));
      }, TURN_MS);
    }

    function runEyes(): void {
      if (!lock.acquire("eyes")) {
        later(runEyes, RETRY_MS);
        return;
      }
      lastSpot = pickEyeSpot(random, lastSpot);
      setEyes(EYE_SPOTS[lastSpot] ?? null);
      later(() => {
        setEyes(null);
        lock.release("eyes");
        later(runEyes, delayBetween(random, EYES_MIN_MS, EYES_MAX_MS));
      }, BLINK_MS);
    }

    later(runRaven, delayBetween(random, RAVEN_MIN_MS, RAVEN_MAX_MS));
    later(runEyes, delayBetween(random, EYES_MIN_MS, EYES_MAX_MS));
    return () => {
      for (const timer of timers) {
        clearTimeout(timer);
      }
      timers.clear();
      lock.release("raven");
      lock.release("eyes");
    };
  }, [enabled, lock, random]);

  return { turning: enabled && turning, eyes: enabled ? eyes : null };
}
