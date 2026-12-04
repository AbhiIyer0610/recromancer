// Pure logic for the roaming ghosts and bats. No imports, no timers, no randomness of its own:
// the caller passes the random source, so every rule here can be tested exhaustively.

export const MAX_GHOSTS = 3;
export const MAX_BATS = 2;
export const MIN_DELAY_MS = 6000;
export const MAX_DELAY_MS = 14000;

export type FloaterKind = "ghost" | "bat";

export interface Floater {
  id: number;
  kind: FloaterKind;
  /** Height in the window, as a percentage from the top. */
  top: number;
  /** Width in pixels. */
  width: number;
  /** How long the crossing takes, in seconds. */
  seconds: number;
  /** Picks the art and the direction. */
  variant: number;
}

export interface Spawn {
  /** Wait this long before the next spawn. An integer from MIN_DELAY_MS to MAX_DELAY_MS. */
  delayMs: number;
  /** The floater to add now, or null when both caps are full. */
  floater: Floater | null;
}

/** Clamp a random value into [0, 1) so that a bad source can never produce 1 or more. */
function unit(random: () => number): number {
  const value = random();
  if (!Number.isFinite(value) || value < 0) {
    return 0;
  }
  return Math.min(value, 0.999999);
}

function between(random: () => number, low: number, high: number): number {
  return low + unit(random) * (high - low);
}

/** A random delay from MIN_DELAY_MS to MAX_DELAY_MS inclusive. */
export function delayFor(random: () => number): number {
  return MIN_DELAY_MS + Math.floor(unit(random) * (MAX_DELAY_MS - MIN_DELAY_MS + 1));
}

/**
 * Decide what to spawn now and how long to wait afterwards. Never takes a kind above its cap. The
 * kind is the only one with room when just one has room; otherwise ghosts are chosen 60 percent of
 * the time. Draws from `random` in a fixed order: delay, kind (only when both have room), top,
 * width, seconds, variant.
 */
export function nextSpawn(active: readonly Floater[], random: () => number, id: number): Spawn {
  const delayMs = delayFor(random);
  const ghosts = active.filter((floater) => floater.kind === "ghost").length;
  const bats = active.length - ghosts;
  const ghostRoom = ghosts < MAX_GHOSTS;
  const batRoom = bats < MAX_BATS;
  if (!ghostRoom && !batRoom) {
    return { delayMs, floater: null };
  }
  const kind: FloaterKind =
    ghostRoom && batRoom ? (unit(random) < 0.6 ? "ghost" : "bat") : ghostRoom ? "ghost" : "bat";
  const top = Math.round(between(random, 6, 72));
  const width =
    kind === "ghost" ? Math.round(between(random, 44, 84)) : Math.round(between(random, 40, 70));
  const seconds =
    kind === "ghost"
      ? Math.round(between(random, 24, 38) * 10) / 10
      : Math.round(between(random, 14, 22) * 10) / 10;
  const variant = Math.floor(unit(random) * 6);
  return { delayMs, floater: { id, kind, top, width, seconds, variant } };
}
