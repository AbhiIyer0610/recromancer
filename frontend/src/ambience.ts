// Pure rules for the quiet background touches: the raven, the glowing eyes and the pointer wisps.
// No imports, no timers, no randomness of its own: the caller passes the random source.

export type Effect = "raven" | "eyes" | "wisps";

export const RAVEN_MIN_MS = 12000;
export const RAVEN_MAX_MS = 20000;
/** How long the raven's head turn lasts. */
export const TURN_MS = 1600;
export const EYES_MIN_MS = 15000;
export const EYES_MAX_MS = 30000;
/** How long a pair of eyes stays: fade in, two blinks, fade out. */
export const BLINK_MS = 2600;
/** A busy effect tries again after this long. */
export const RETRY_MS = 1000;
export const WISP_MAX = 8;
export const WISP_LIFE_MS = 700;

/** Clamp a random value into [0, 1), so that a bad source can never produce 1 or more. */
export function unit(random: () => number): number {
  const value = random();
  if (!Number.isFinite(value) || value < 0) {
    return 0;
  }
  return Math.min(value, 0.999999);
}

/** An integer from `min` to `max` inclusive. */
export function delayBetween(random: () => number, min: number, max: number): number {
  return min + Math.floor(unit(random) * (max - min + 1));
}

export interface EyeSpot {
  left: string;
  top: string;
}

/** Dark gaps between the scenery items, as percentages of the window. */
export const EYE_SPOTS: readonly EyeSpot[] = [
  { left: "19%", top: "62%" },
  { left: "80%", top: "54%" },
  { left: "8%", top: "28%" },
];

/** The index of the next spot, never the same as the previous one. */
export function pickEyeSpot(random: () => number, previous: number | null): number {
  const index = Math.floor(unit(random) * EYE_SPOTS.length);
  return index === previous ? (index + 1) % EYE_SPOTS.length : index;
}

/**
 * Only one of the raven, the eyes and the wisps may move at a time. An effect takes the lock for as
 * long as it moves. `acquire` is true when the lock is free or already held by the same effect (the
 * wisps take it again for each wisp); `release` does nothing for an effect that does not hold it.
 */
export interface MotionLock {
  acquire(effect: Effect): boolean;
  release(effect: Effect): void;
  holder(): Effect | null;
}

export function createMotionLock(): MotionLock {
  let holder: Effect | null = null;
  return {
    acquire(effect) {
      if (holder === null || holder === effect) {
        holder = effect;
        return true;
      }
      return false;
    },
    release(effect) {
      if (holder === effect) {
        holder = null;
      }
    },
    holder() {
      return holder;
    },
  };
}
