import { act, fireEvent, render } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { BOO_MS, Floaters } from "./Floaters";

let hidden = false;

function setHidden(value: boolean): void {
  hidden = value;
  document.dispatchEvent(new Event("visibilitychange"));
}

function advance(ms: number): void {
  act(() => {
    vi.advanceTimersByTime(ms);
  });
}

function counts(container: HTMLElement): { ghosts: number; bats: number } {
  return {
    ghosts: container.querySelectorAll(".floater").length,
    bats: container.querySelectorAll(".bat").length,
  };
}

beforeEach(() => {
  vi.useFakeTimers();
  hidden = false;
  Object.defineProperty(document, "hidden", { configurable: true, get: () => hidden });
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  Reflect.deleteProperty(document, "hidden");
});

describe("Floaters: timing", () => {
  it("spawns nothing before 6000 ms and one floater at exactly 6000 ms (smallest delay)", () => {
    const { container } = render(<Floaters random={() => 0} />);
    advance(5999);
    expect(counts(container)).toEqual({ ghosts: 0, bats: 0 });
    advance(1);
    expect(counts(container).ghosts + counts(container).bats).toBe(1);
  });

  it("spawns nothing before 14000 ms and one floater at exactly 14000 ms (largest delay)", () => {
    const { container } = render(<Floaters random={() => 0.999999} />);
    advance(13999);
    expect(counts(container)).toEqual({ ghosts: 0, bats: 0 });
    advance(1);
    expect(counts(container).ghosts + counts(container).bats).toBe(1);
  });

  it("spawns the next one after another delay in the 6 to 14 second range", () => {
    const { container } = render(<Floaters random={() => 0} />);
    advance(6000);
    expect(counts(container).ghosts).toBe(1);
    advance(5999);
    expect(counts(container).ghosts).toBe(1);
    advance(1);
    expect(counts(container).ghosts).toBe(2);
  });
});

describe("Floaters: caps", () => {
  it("never shows more than 3 ghosts or 2 bats, and does reach those numbers", () => {
    const { container } = render(<Floaters random={() => 0} />);
    let mostGhosts = 0;
    let mostBats = 0;
    for (let second = 0; second < 240; second += 1) {
      advance(1000);
      const now = counts(container);
      expect(now.ghosts).toBeLessThanOrEqual(3);
      expect(now.bats).toBeLessThanOrEqual(2);
      mostGhosts = Math.max(mostGhosts, now.ghosts);
      mostBats = Math.max(mostBats, now.bats);
    }
    expect(mostGhosts).toBe(3);
    expect(mostBats).toBe(2);
  });

  it("removes a floater after its crossing plus half a second, so the field does not fill up", () => {
    // random 0.999999 always picks a bat, with a 22 s crossing and a 14 s delay between spawns.
    const { container } = render(<Floaters random={() => 0.999999} />);
    advance(14_000);
    expect(counts(container).bats).toBe(1);
    advance(14_000);
    expect(counts(container).bats).toBe(2);
    // The first bat came at 14 s and goes at 14 s + 22 s + 0.5 s = 36.5 s.
    advance(8499);
    expect(counts(container).bats).toBe(2);
    advance(1);
    expect(counts(container).bats).toBe(1);
  });
});

describe("Floaters: hidden document", () => {
  it("spawns nothing while the document is hidden", () => {
    hidden = true;
    const { container } = render(<Floaters random={() => 0} />);
    advance(120_000);
    expect(counts(container)).toEqual({ ghosts: 0, bats: 0 });
    expect(vi.getTimerCount()).toBe(0);
  });

  it("starts again, with a fresh delay, when the document is shown", () => {
    hidden = true;
    const { container } = render(<Floaters random={() => 0} />);
    advance(30_000);
    setHidden(false);
    advance(5999);
    expect(counts(container)).toEqual({ ghosts: 0, bats: 0 });
    advance(1);
    expect(counts(container).ghosts + counts(container).bats).toBe(1);
  });

  it("pauses the spawn timer when the document becomes hidden", () => {
    const { container } = render(<Floaters random={() => 0} />);
    advance(3000);
    setHidden(true);
    expect(vi.getTimerCount()).toBe(0);
    advance(60_000);
    expect(counts(container)).toEqual({ ghosts: 0, bats: 0 });
    setHidden(false);
    advance(6000);
    expect(counts(container).ghosts + counts(container).bats).toBe(1);
  });

  it("does not spawn when the timer fires just after the document was hidden", () => {
    const { container } = render(<Floaters random={() => 0} />);
    // Hidden without the event, as can happen on a slow tab: the timer must still check.
    hidden = true;
    advance(6000);
    expect(counts(container)).toEqual({ ghosts: 0, bats: 0 });
  });
});

describe("Floaters: reduced motion", () => {
  it("renders nothing and sets no timer when the user prefers reduced motion", () => {
    vi.stubGlobal(
      "matchMedia",
      vi.fn(() => ({ matches: true, addEventListener: vi.fn(), removeEventListener: vi.fn() })),
    );
    const { container } = render(<Floaters random={() => 0} />);
    expect(container.querySelector(".floaters")).toBeNull();
    expect(vi.getTimerCount()).toBe(0);
    advance(120_000);
    expect(container.firstChild).toBeNull();
  });
});

describe("Floaters: cleanup and decoration", () => {
  it("clears every timer and listener on unmount", () => {
    const { container, unmount } = render(<Floaters random={() => 0} />);
    advance(6000);
    expect(counts(container).ghosts).toBe(1);
    expect(vi.getTimerCount()).toBeGreaterThan(0);
    unmount();
    expect(vi.getTimerCount()).toBe(0);
    setHidden(true);
    setHidden(false);
    expect(vi.getTimerCount()).toBe(0);
  });

  it("is aria-hidden, has nothing focusable and gives the pointer no target", () => {
    const { container } = render(<Floaters random={() => 0} />);
    advance(60_000);
    const layer = container.querySelector(".floaters");
    expect(layer).toHaveAttribute("aria-hidden", "true");
    expect(layer?.querySelectorAll("svg").length).toBeGreaterThan(0);
    expect(layer?.querySelector("a, button, input, select, textarea, [tabindex]")).toBeNull();
    for (const svg of layer?.querySelectorAll("svg") ?? []) {
      expect(svg).toHaveAttribute("aria-hidden", "true");
      expect(svg).toHaveAttribute("focusable", "false");
    }
  });

  it("gives a bat one pass, with its own duration", () => {
    // random 0.7 picks a bat when both kinds have room.
    const { container } = render(<Floaters random={() => 0.7} />);
    advance(60_000);
    const bat = container.querySelector<HTMLElement>(".bat");
    expect(bat).not.toBeNull();
    expect(bat?.style.animationIterationCount).toBe("1");
    expect(bat?.style.animationDuration).toMatch(/s$/);
  });
});

describe("Floaters: popping a ghost (Requirement 9.7d)", () => {
  function ghostBody(container: HTMLElement): Element {
    const body = container.querySelector(".floater path.g-body");
    if (body === null) {
      throw new Error("no ghost body to click");
    }
    return body;
  }

  it("removes the ghost, shows Boo! for 700 ms and calls onPop once", () => {
    const onPop = vi.fn();
    const { container } = render(<Floaters random={() => 0} onPop={onPop} />);
    advance(6000);
    expect(counts(container).ghosts).toBe(1);
    fireEvent.click(ghostBody(container));
    expect(counts(container).ghosts).toBe(0);
    expect(onPop).toHaveBeenCalledTimes(1);
    const label = container.querySelector(".boo");
    expect(label?.textContent).toBe("Boo!");
    expect(label).toHaveAttribute("style");
    advance(BOO_MS - 1);
    expect(container.querySelectorAll(".boo")).toHaveLength(1);
    advance(1);
    expect(container.querySelectorAll(".boo")).toHaveLength(0);
    expect(BOO_MS).toBe(700);
  });

  it("puts the label over the middle of the top of the ghost", () => {
    const { container } = render(<Floaters random={() => 0} />);
    advance(6000);
    const ghost = container.querySelector<HTMLElement>(".floater");
    vi.spyOn(ghost as HTMLElement, "getBoundingClientRect").mockReturnValue({
      left: 100,
      top: 200,
      width: 60,
      height: 80,
      right: 160,
      bottom: 280,
      x: 100,
      y: 200,
      toJSON: () => ({}),
    });
    fireEvent.click(ghostBody(container));
    const label = container.querySelector<HTMLElement>(".boo");
    expect(label?.style.left).toBe("130px");
    expect(label?.style.top).toBe("200px");
  });

  it("clears the ghost's removal timer, so only the next spawn and the label timer are left", () => {
    const { container } = render(<Floaters random={() => 0} />);
    advance(6000);
    // Before the pop: the spawn timer and the ghost's removal timer.
    expect(vi.getTimerCount()).toBe(2);
    fireEvent.click(ghostBody(container));
    // After the pop: the spawn timer and the label timer.
    expect(vi.getTimerCount()).toBe(2);
    advance(BOO_MS);
    expect(vi.getTimerCount()).toBe(1);
  });

  it("works without an onPop", () => {
    const { container } = render(<Floaters random={() => 0} />);
    advance(6000);
    expect(() => {
      fireEvent.click(ghostBody(container));
    }).not.toThrow();
    expect(counts(container).ghosts).toBe(0);
  });

  it("pops only the ghost that was clicked", () => {
    const onPop = vi.fn();
    const { container } = render(<Floaters random={() => 0} onPop={onPop} />);
    advance(12_000);
    expect(counts(container).ghosts).toBe(2);
    fireEvent.click(ghostBody(container));
    expect(counts(container).ghosts).toBe(1);
    expect(onPop).toHaveBeenCalledTimes(1);
  });

  it("does not pop a bat", () => {
    const onPop = vi.fn();
    const { container } = render(<Floaters random={() => 0.999999} onPop={onPop} />);
    advance(14_000);
    expect(counts(container).bats).toBe(1);
    fireEvent.click(container.querySelector(".bat svg") as Element);
    fireEvent.click(container.querySelector(".bat") as Element);
    expect(counts(container).bats).toBe(1);
    expect(onPop).not.toHaveBeenCalled();
    expect(container.querySelector(".boo")).toBeNull();
  });

  it("ignores a click on the layer or on the crossing wrapper, away from a ghost", () => {
    const onPop = vi.fn();
    const { container } = render(<Floaters random={() => 0} onPop={onPop} />);
    advance(6000);
    fireEvent.click(container.querySelector(".floaters") as Element);
    fireEvent.click(container.querySelector(".sail") as Element);
    expect(counts(container).ghosts).toBe(1);
    expect(onPop).not.toHaveBeenCalled();
  });

  it("is inert for the keyboard: no key pops a ghost and nothing is focusable", () => {
    const onPop = vi.fn();
    const { container } = render(<Floaters random={() => 0} onPop={onPop} />);
    advance(6000);
    const body = ghostBody(container);
    for (const key of ["Enter", " ", "Spacebar"]) {
      fireEvent.keyDown(body, { key });
      fireEvent.keyUp(body, { key });
      fireEvent.keyPress(body, { key, charCode: 13 });
    }
    expect(counts(container).ghosts).toBe(1);
    expect(onPop).not.toHaveBeenCalled();
    expect(container.querySelector("a, button, input, select, textarea, [tabindex], [role]")).toBeNull();
    expect(container.querySelector(".floaters")).toHaveAttribute("aria-hidden", "true");
    expect(container.querySelector(".boo")).toBeNull();
  });

  it("keeps the label hidden from assistive technology and unfocusable", () => {
    const { container } = render(<Floaters random={() => 0} />);
    advance(6000);
    fireEvent.click(ghostBody(container));
    const label = container.querySelector(".boo");
    expect(label?.closest("[aria-hidden='true']")).not.toBeNull();
    expect(label?.matches("[tabindex], button, a")).toBe(false);
  });

  it("clears the label timer on unmount", () => {
    const { container, unmount } = render(<Floaters random={() => 0} />);
    advance(6000);
    fireEvent.click(ghostBody(container));
    unmount();
    expect(vi.getTimerCount()).toBe(0);
  });
});