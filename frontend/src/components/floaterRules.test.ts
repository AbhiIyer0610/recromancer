import { describe, expect, it } from "vitest";
import {
  type Floater,
  MAX_BATS,
  MAX_DELAY_MS,
  MAX_GHOSTS,
  MIN_DELAY_MS,
  delayFor,
  nextSpawn,
} from "./floaterRules";

/** A small deterministic generator (Park-Miller), so the exhaustive loops below are repeatable. */
function seeded(seed: number): () => number {
  let state = seed;
  return () => {
    state = (state * 16807) % 2147483647;
    return (state - 1) / 2147483646;
  };
}

function floater(kind: "ghost" | "bat", id: number): Floater {
  return { id, kind, top: 20, width: 50, seconds: 20, variant: 0 };
}

function setWith(ghosts: number, bats: number): Floater[] {
  return [
    ...Array.from({ length: ghosts }, (_, index) => floater("ghost", index)),
    ...Array.from({ length: bats }, (_, index) => floater("bat", 100 + index)),
  ];
}

describe("constants", () => {
  it("are the numbers in Requirement 8.10", () => {
    expect(MAX_GHOSTS).toBe(3);
    expect(MAX_BATS).toBe(2);
    expect(MIN_DELAY_MS).toBe(6000);
    expect(MAX_DELAY_MS).toBe(14000);
  });
});

describe("delayFor", () => {
  it("gives exactly 6000 for 0 and exactly 14000 for the largest value below 1", () => {
    expect(delayFor(() => 0)).toBe(6000);
    expect(delayFor(() => 0.999999)).toBe(14000);
    expect(delayFor(() => 1 - Number.EPSILON)).toBe(14000);
  });

  it("clamps a bad random source into range", () => {
    for (const bad of [1, 2, 1e9, -1, -0.5, Number.NaN, Number.POSITIVE_INFINITY, Number.NEGATIVE_INFINITY]) {
      const delay = delayFor(() => bad);
      expect(delay).toBeGreaterThanOrEqual(6000);
      expect(delay).toBeLessThanOrEqual(14000);
      expect(Number.isInteger(delay)).toBe(true);
    }
  });

  it("is an integer from 6000 to 14000 inclusive for many random values, and reaches both ends nearly", () => {
    const random = seeded(7);
    let low = Number.POSITIVE_INFINITY;
    let high = 0;
    for (let i = 0; i < 5000; i += 1) {
      const delay = delayFor(random);
      expect(Number.isInteger(delay)).toBe(true);
      expect(delay).toBeGreaterThanOrEqual(6000);
      expect(delay).toBeLessThanOrEqual(14000);
      low = Math.min(low, delay);
      high = Math.max(high, delay);
    }
    expect(low).toBeLessThan(6200);
    expect(high).toBeGreaterThan(13800);
  });
});

describe("nextSpawn", () => {
  it("returns no floater, but still a delay, when both caps are full", () => {
    const spawn = nextSpawn(setWith(3, 2), () => 0.5, 9);
    expect(spawn.floater).toBeNull();
    expect(spawn.delayMs).toBeGreaterThanOrEqual(6000);
    expect(spawn.delayMs).toBeLessThanOrEqual(14000);
  });

  it("chooses the only kind that has room", () => {
    for (const value of [0, 0.3, 0.6, 0.9, 0.999999]) {
      expect(nextSpawn(setWith(3, 0), () => value, 1).floater?.kind).toBe("bat");
      expect(nextSpawn(setWith(3, 1), () => value, 1).floater?.kind).toBe("bat");
      expect(nextSpawn(setWith(0, 2), () => value, 1).floater?.kind).toBe("ghost");
      expect(nextSpawn(setWith(2, 2), () => value, 1).floater?.kind).toBe("ghost");
    }
  });

  it("can choose either kind when both have room", () => {
    const kinds = new Set<string>();
    const random = seeded(3);
    for (let i = 0; i < 200; i += 1) {
      kinds.add(nextSpawn([], random, i).floater?.kind ?? "none");
    }
    expect(kinds).toEqual(new Set(["ghost", "bat"]));
  });

  it("works on an empty set at the two ends of the random range", () => {
    for (const value of [0, 0.999999]) {
      const spawn = nextSpawn([], () => value, 5);
      expect(spawn.floater).not.toBeNull();
      expect(spawn.floater?.id).toBe(5);
    }
  });

  it("keeps every value in its range, over many random sets and sources", () => {
    const random = seeded(11);
    for (let trial = 0; trial < 3000; trial += 1) {
      const ghosts = Math.floor(random() * 4);
      const bats = Math.floor(random() * 3);
      const active = setWith(ghosts, bats);
      const { delayMs, floater: spawned } = nextSpawn(active, random, trial);
      expect(Number.isInteger(delayMs)).toBe(true);
      expect(delayMs).toBeGreaterThanOrEqual(6000);
      expect(delayMs).toBeLessThanOrEqual(14000);
      if (ghosts >= 3 && bats >= 2) {
        expect(spawned).toBeNull();
        continue;
      }
      expect(spawned).not.toBeNull();
      if (spawned === null) {
        continue;
      }
      // The oracle: adding the floater never takes a kind above its cap.
      const after = [...active, spawned];
      expect(after.filter((entry) => entry.kind === "ghost").length).toBeLessThanOrEqual(3);
      expect(after.filter((entry) => entry.kind === "bat").length).toBeLessThanOrEqual(2);
      expect(spawned.top).toBeGreaterThanOrEqual(6);
      expect(spawned.top).toBeLessThanOrEqual(72);
      expect(Number.isInteger(spawned.variant)).toBe(true);
      expect(spawned.variant).toBeGreaterThanOrEqual(0);
      expect(spawned.variant).toBeLessThan(6);
      if (spawned.kind === "ghost") {
        expect(spawned.width).toBeGreaterThanOrEqual(44);
        expect(spawned.width).toBeLessThanOrEqual(84);
        expect(spawned.seconds).toBeGreaterThanOrEqual(24);
        expect(spawned.seconds).toBeLessThanOrEqual(38);
      } else {
        expect(spawned.width).toBeGreaterThanOrEqual(40);
        expect(spawned.width).toBeLessThanOrEqual(70);
        expect(spawned.seconds).toBeGreaterThanOrEqual(14);
        expect(spawned.seconds).toBeLessThanOrEqual(22);
      }
    }
  });

  it("stays in range at the extremes of the random source", () => {
    for (const value of [0, 0.999999, 1, 5, -3, Number.NaN]) {
      const spawn = nextSpawn([], () => value, 1);
      expect(spawn.floater?.top).toBeGreaterThanOrEqual(6);
      expect(spawn.floater?.top).toBeLessThanOrEqual(72);
    }
  });

  it("is a pure function: the same inputs give the same answer and the input is not changed", () => {
    const active = setWith(1, 1);
    const copy = JSON.stringify(active);
    const first = nextSpawn(active, seeded(5), 4);
    const second = nextSpawn(active, seeded(5), 4);
    expect(second).toEqual(first);
    expect(JSON.stringify(active)).toBe(copy);
  });

  it("never lets a long simulation exceed the caps", () => {
    const random = seeded(99);
    let active: Floater[] = [];
    for (let step = 0; step < 2000; step += 1) {
      const { floater: spawned } = nextSpawn(active, random, step);
      if (spawned !== null) {
        active = [...active, spawned];
      }
      // Remove one at random now and then, like a floater leaving the window.
      if (random() < 0.4 && active.length > 0) {
        const index = Math.floor(random() * active.length);
        active = active.filter((_, position) => position !== index);
      }
      expect(active.filter((entry) => entry.kind === "ghost").length).toBeLessThanOrEqual(3);
      expect(active.filter((entry) => entry.kind === "bat").length).toBeLessThanOrEqual(2);
    }
  });
});
