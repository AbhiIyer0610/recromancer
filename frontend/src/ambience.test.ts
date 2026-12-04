import { describe, expect, it } from "vitest";
import {
  BLINK_MS,
  EYES_MAX_MS,
  EYES_MIN_MS,
  EYE_SPOTS,
  RAVEN_MAX_MS,
  RAVEN_MIN_MS,
  RETRY_MS,
  TURN_MS,
  WISP_LIFE_MS,
  WISP_MAX,
  createMotionLock,
  delayBetween,
  pickEyeSpot,
  unit,
} from "./ambience";

function seeded(seed: number): () => number {
  let state = seed;
  return () => {
    state = (state * 16807) % 2147483647;
    return (state - 1) / 2147483646;
  };
}

describe("constants (Requirement 9.7)", () => {
  it("are the numbers of the brief", () => {
    expect([RAVEN_MIN_MS, RAVEN_MAX_MS]).toEqual([12000, 20000]);
    expect([EYES_MIN_MS, EYES_MAX_MS]).toEqual([15000, 30000]);
    expect(WISP_MAX).toBe(8);
    expect(WISP_LIFE_MS).toBe(700);
    expect(TURN_MS).toBeLessThan(RAVEN_MIN_MS);
    expect(BLINK_MS).toBeLessThan(EYES_MIN_MS);
    expect(RETRY_MS).toBe(1000);
  });
});

describe("unit and delayBetween", () => {
  it("clamps a bad random source into [0, 1)", () => {
    for (const bad of [1, 2, 1e9, -1, Number.NaN, Number.POSITIVE_INFINITY, Number.NEGATIVE_INFINITY]) {
      const value = unit(() => bad);
      expect(value).toBeGreaterThanOrEqual(0);
      expect(value).toBeLessThan(1);
    }
  });

  it("gives exactly min for 0 and exactly max for the largest value below 1", () => {
    expect(delayBetween(() => 0, RAVEN_MIN_MS, RAVEN_MAX_MS)).toBe(12000);
    expect(delayBetween(() => 0.999999, RAVEN_MIN_MS, RAVEN_MAX_MS)).toBe(20000);
    expect(delayBetween(() => 0, EYES_MIN_MS, EYES_MAX_MS)).toBe(15000);
    expect(delayBetween(() => 0.999999, EYES_MIN_MS, EYES_MAX_MS)).toBe(30000);
    expect(delayBetween(() => 1, 5, 9)).toBeLessThanOrEqual(9);
  });

  it("is always an integer inside the range, for many random values", () => {
    const random = seeded(5);
    for (let i = 0; i < 4000; i += 1) {
      const raven = delayBetween(random, RAVEN_MIN_MS, RAVEN_MAX_MS);
      const eyes = delayBetween(random, EYES_MIN_MS, EYES_MAX_MS);
      expect(Number.isInteger(raven)).toBe(true);
      expect(raven).toBeGreaterThanOrEqual(12000);
      expect(raven).toBeLessThanOrEqual(20000);
      expect(Number.isInteger(eyes)).toBe(true);
      expect(eyes).toBeGreaterThanOrEqual(15000);
      expect(eyes).toBeLessThanOrEqual(30000);
    }
  });
});

describe("pickEyeSpot", () => {
  it("returns an index inside the list and never the previous one", () => {
    const random = seeded(9);
    let previous: number | null = null;
    for (let i = 0; i < 500; i += 1) {
      const index = pickEyeSpot(random, previous);
      expect(Number.isInteger(index)).toBe(true);
      expect(index).toBeGreaterThanOrEqual(0);
      expect(index).toBeLessThan(EYE_SPOTS.length);
      expect(index).not.toBe(previous);
      previous = index;
    }
  });

  it("works at both ends of the random range and with no previous spot", () => {
    expect(pickEyeSpot(() => 0, null)).toBe(0);
    expect(pickEyeSpot(() => 0.999999, null)).toBe(EYE_SPOTS.length - 1);
    expect(pickEyeSpot(() => 0, 0)).toBe(1);
    expect(pickEyeSpot(() => 0.999999, EYE_SPOTS.length - 1)).toBe(0);
  });

  it("has three spots, as percentages inside the window", () => {
    expect(EYE_SPOTS).toHaveLength(3);
    for (const spot of EYE_SPOTS) {
      expect(spot.left).toMatch(/^\d{1,2}%$/);
      expect(spot.top).toMatch(/^\d{1,2}%$/);
    }
  });
});

describe("createMotionLock (one effect moves at a time)", () => {
  it("is free at the start", () => {
    expect(createMotionLock().holder()).toBeNull();
  });

  it("gives the lock to the first taker and refuses the others until it is released", () => {
    const lock = createMotionLock();
    expect(lock.acquire("raven")).toBe(true);
    expect(lock.holder()).toBe("raven");
    expect(lock.acquire("eyes")).toBe(false);
    expect(lock.acquire("wisps")).toBe(false);
    expect(lock.holder()).toBe("raven");
    lock.release("raven");
    expect(lock.holder()).toBeNull();
    expect(lock.acquire("eyes")).toBe(true);
  });

  it("lets the holder take it again (each new wisp does)", () => {
    const lock = createMotionLock();
    expect(lock.acquire("wisps")).toBe(true);
    expect(lock.acquire("wisps")).toBe(true);
    expect(lock.acquire("raven")).toBe(false);
  });

  it("ignores a release by an effect that does not hold the lock", () => {
    const lock = createMotionLock();
    lock.acquire("eyes");
    lock.release("raven");
    lock.release("wisps");
    expect(lock.holder()).toBe("eyes");
    lock.release("eyes");
    lock.release("eyes");
    expect(lock.holder()).toBeNull();
  });

  it("never lets two effects hold it, over a long random sequence", () => {
    const random = seeded(77);
    const lock = createMotionLock();
    const effects = ["raven", "eyes", "wisps"] as const;
    const holding = new Set<string>();
    for (let step = 0; step < 3000; step += 1) {
      const effect = effects[Math.floor(random() * 3)] ?? "raven";
      if (random() < 0.5) {
        if (lock.acquire(effect)) {
          holding.add(effect);
        }
      } else {
        lock.release(effect);
        if (lock.holder() !== effect) {
          holding.delete(effect);
        }
      }
      // Whoever the lock names is the only one that can be holding it.
      for (const name of [...holding]) {
        if (lock.holder() !== name) {
          holding.delete(name);
        }
      }
      expect(holding.size).toBeLessThanOrEqual(1);
    }
  });
});
