import { act, render } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { EYE_SPOTS } from "../ambience";
import { Backdrop } from "./Backdrop";

function advance(ms: number): void {
  act(() => {
    vi.advanceTimersByTime(ms);
  });
}

function turning(container: HTMLElement): boolean {
  return container.querySelector(".tree .raven svg.turning") !== null;
}

function eyeCount(container: HTMLElement): number {
  return container.querySelectorAll(".eyes").length;
}

beforeEach(() => {
  vi.useFakeTimers();
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("the raven (Requirement 9.7a)", () => {
  it("sits on the dead tree, hidden from assistive technology, and does not turn at first", () => {
    const { container } = render(<Backdrop random={() => 0} />);
    const raven = container.querySelector(".tree .raven svg");
    expect(raven).not.toBeNull();
    expect(raven).toHaveAttribute("aria-hidden", "true");
    expect(raven).toHaveAttribute("focusable", "false");
    expect(raven?.querySelector("g.raven-head")).not.toBeNull();
    expect(container.querySelector(".tree")).toHaveClass("rail");
    expect(turning(container)).toBe(false);
  });

  it("turns its head after exactly 12 s at the earliest, for 1.6 s, then again 12 s later", () => {
    const { container } = render(<Backdrop random={() => 0} />);
    advance(11_999);
    expect(turning(container)).toBe(false);
    advance(1);
    expect(turning(container)).toBe(true);
    advance(1599);
    expect(turning(container)).toBe(true);
    advance(1);
    expect(turning(container)).toBe(false);
    // The next turn comes one full interval after this one ended: 13.6 s + 12 s.
    advance(11_999);
    expect(turning(container)).toBe(false);
    advance(1);
    expect(turning(container)).toBe(true);
  });

  it("turns after exactly 20 s at the latest", () => {
    const { container } = render(<Backdrop random={() => 0.999999} />);
    advance(19_999);
    expect(turning(container)).toBe(false);
    advance(1);
    expect(turning(container)).toBe(true);
  });
});

describe("the eyes (Requirement 9.7b)", () => {
  it("appear after 15 s at the earliest, in one of the dark gaps, for 2.6 s, and then go", () => {
    const { container } = render(<Backdrop random={() => 0} />);
    advance(14_999);
    expect(eyeCount(container)).toBe(0);
    advance(1);
    expect(eyeCount(container)).toBe(1);
    const element = container.querySelector<HTMLElement>(".eyes");
    expect(element?.style.left).toBe(EYE_SPOTS[0]?.left);
    expect(element?.style.top).toBe(EYE_SPOTS[0]?.top);
    expect(element).toHaveClass("rail");
    expect(element?.querySelector("svg")).toHaveAttribute("aria-hidden", "true");
    advance(2599);
    expect(eyeCount(container)).toBe(1);
    advance(1);
    expect(eyeCount(container)).toBe(0);
  });

  it("appear after 30 s at the latest", () => {
    const { container } = render(<Backdrop random={() => 0.999999} />);
    advance(29_999);
    expect(eyeCount(container)).toBe(0);
    advance(1);
    expect(eyeCount(container)).toBe(1);
  });

  it("come back after 15 s, in a different gap", () => {
    const { container } = render(<Backdrop random={() => 0} />);
    advance(15_000);
    const first = container.querySelector<HTMLElement>(".eyes")?.style.left;
    advance(2600);
    advance(14_999);
    expect(eyeCount(container)).toBe(0);
    advance(1);
    expect(eyeCount(container)).toBe(1);
    expect(container.querySelector<HTMLElement>(".eyes")?.style.left).not.toBe(first);
  });
});

describe("one at a time (Requirement 9.8)", () => {
  it("makes the eyes wait, and retry every second, while the raven is turning", () => {
    // The raven is due at 14.5 s (0.3125), the eyes at 15 s (0). The raven turns until 16.1 s.
    const values = [0.3125, 0];
    const random = () => values.shift() ?? 0;
    const { container } = render(<Backdrop random={random} />);
    advance(14_499);
    expect(turning(container)).toBe(false);
    advance(1);
    expect(turning(container)).toBe(true);
    advance(500);
    expect(turning(container)).toBe(true);
    expect(eyeCount(container)).toBe(0);
    advance(1099);
    expect(turning(container)).toBe(true);
    expect(eyeCount(container)).toBe(0);
    advance(1);
    expect(turning(container)).toBe(false);
    // The eyes were due at 15 s, tried again at 16 s (busy), and now try at 17 s.
    advance(899);
    expect(eyeCount(container)).toBe(0);
    advance(1);
    expect(eyeCount(container)).toBe(1);
    expect(turning(container)).toBe(false);
  });

  it("never shows the turn and the eyes together, over four minutes", () => {
    const { container } = render(<Backdrop random={() => 0} />);
    let sawTurn = false;
    let sawEyes = false;
    for (let step = 0; step < 240; step += 1) {
      advance(1000);
      const t = turning(container);
      const e = eyeCount(container);
      expect(e).toBeLessThanOrEqual(1);
      expect(t && e > 0).toBe(false);
      sawTurn ||= t;
      sawEyes ||= e > 0;
    }
    expect(sawTurn).toBe(true);
    expect(sawEyes).toBe(true);
  });
});

describe("cleanup and reduced motion (Requirements 9.10 and 9.11)", () => {
  it("sets two timers and clears them on unmount", () => {
    const { unmount } = render(<Backdrop random={() => 0} />);
    expect(vi.getTimerCount()).toBe(2);
    unmount();
    expect(vi.getTimerCount()).toBe(0);
  });

  it("clears a running turn on unmount", () => {
    const { unmount } = render(<Backdrop random={() => 0} />);
    advance(12_000);
    expect(vi.getTimerCount()).toBeGreaterThan(0);
    unmount();
    expect(vi.getTimerCount()).toBe(0);
  });

  it("shows the raven still, and no eyes, and sets no timer, when motion is reduced", () => {
    vi.stubGlobal(
      "matchMedia",
      vi.fn(() => ({ matches: true, addEventListener: vi.fn(), removeEventListener: vi.fn() })),
    );
    const { container } = render(<Backdrop random={() => 0} />);
    expect(container.querySelector(".tree .raven svg")).not.toBeNull();
    expect(vi.getTimerCount()).toBe(0);
    advance(120_000);
    expect(turning(container)).toBe(false);
    expect(eyeCount(container)).toBe(0);
  });

  it("keeps the rail count at nine while no eyes show, and adds one rail piece while they do", () => {
    const { container } = render(<Backdrop random={() => 0} />);
    expect(container.querySelectorAll(".rail")).toHaveLength(9);
    advance(15_000);
    expect(container.querySelectorAll(".rail")).toHaveLength(10);
  });
});
