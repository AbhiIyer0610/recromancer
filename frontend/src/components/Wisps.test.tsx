import { act, render } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { WISP_LIFE_MS, WISP_MAX, createMotionLock } from "../ambience";
import { Mist } from "./Mist";
import { Wisps } from "./Wisps";

let frames: FrameRequestCallback[] = [];

function Page({ lock }: { lock: ReturnType<typeof createMotionLock> }) {
  return (
    <div>
      <Wisps lock={lock} />
      <form className="ask">
        <label id="label" htmlFor="field">
          Label
        </label>
        <input id="field" />
      </form>
      <button id="button" type="button">
        Button
      </button>
      <a id="link" href="#x">
        Link
      </a>
      <article className="answer-card">
        <p id="inside-card">Inside</p>
      </article>
      <p id="free">Free space</p>
    </div>
  );
}

function pointerMove(target: EventTarget, x = 10, y = 20): void {
  target.dispatchEvent(new MouseEvent("pointermove", { bubbles: true, clientX: x, clientY: y }));
}

function flush(): void {
  const callbacks = frames;
  frames = [];
  act(() => {
    for (const callback of callbacks) {
      callback(0);
    }
  });
}

function advance(ms: number): void {
  act(() => {
    vi.advanceTimersByTime(ms);
  });
}

function count(container: HTMLElement): number {
  return container.querySelectorAll(".wisp").length;
}

function byId(container: HTMLElement, id: string): HTMLElement {
  const element = container.querySelector<HTMLElement>(`#${id}`);
  if (element === null) {
    throw new Error(`#${id} missing`);
  }
  return element;
}

beforeEach(() => {
  vi.useFakeTimers();
  frames = [];
  vi.stubGlobal(
    "requestAnimationFrame",
    vi.fn((callback: FrameRequestCallback) => frames.push(callback)),
  );
  vi.stubGlobal(
    "cancelAnimationFrame",
    vi.fn(() => {
      frames = [];
    }),
  );
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("Wisps: spawning", () => {
  it("spawns at most one wisp per animation frame, however many events arrive", () => {
    const { container } = render(<Page lock={createMotionLock()} />);
    for (let i = 0; i < 30; i += 1) {
      pointerMove(window, 100 + i, 50);
    }
    expect(frames).toHaveLength(1);
    expect(count(container)).toBe(0);
    flush();
    expect(count(container)).toBe(1);
    pointerMove(window, 1, 1);
    pointerMove(window, 2, 2);
    expect(frames).toHaveLength(1);
    flush();
    expect(count(container)).toBe(2);
  });

  it("puts a wisp where the pointer was last seen in that frame", () => {
    const { container } = render(<Page lock={createMotionLock()} />);
    pointerMove(window, 120, 80);
    pointerMove(window, 130, 90);
    flush();
    const wisp = container.querySelector<HTMLElement>(".wisp");
    expect(wisp?.style.left).toBe("130px");
    expect(wisp?.style.top).toBe("90px");
  });

  it("never has more than 8 alive", () => {
    const { container } = render(<Page lock={createMotionLock()} />);
    for (let i = 0; i < 40; i += 1) {
      pointerMove(window, i, i);
      flush();
      expect(count(container)).toBeLessThanOrEqual(WISP_MAX);
    }
    expect(WISP_MAX).toBe(8);
    expect(count(container)).toBe(8);
  });

  it("removes each wisp after exactly 700 ms and lets new ones in again", () => {
    const { container } = render(<Page lock={createMotionLock()} />);
    pointerMove(window);
    flush();
    expect(count(container)).toBe(1);
    advance(WISP_LIFE_MS - 1);
    expect(count(container)).toBe(1);
    advance(1);
    expect(count(container)).toBe(0);
    expect(WISP_LIFE_MS).toBe(700);
    pointerMove(window);
    flush();
    expect(count(container)).toBe(1);
  });

  it("removes wisps one by one, oldest first", () => {
    const { container } = render(<Page lock={createMotionLock()} />);
    pointerMove(window, 1, 1);
    flush();
    advance(300);
    pointerMove(window, 2, 2);
    flush();
    expect(count(container)).toBe(2);
    advance(400);
    expect(count(container)).toBe(1);
    expect(container.querySelector<HTMLElement>(".wisp")?.style.left).toBe("2px");
    advance(300);
    expect(count(container)).toBe(0);
  });
});

describe("Wisps: where they are not drawn", () => {
  it("draws none over the question box, a button, a link, an input, a label or the answer card", () => {
    const { container } = render(<Page lock={createMotionLock()} />);
    for (const id of ["field", "label", "button", "link", "inside-card"]) {
      pointerMove(byId(container, id));
      flush();
      expect(count(container), id).toBe(0);
    }
    pointerMove(container.querySelector(".ask") ?? window);
    flush();
    expect(count(container), "the form itself").toBe(0);
  });

  it("draws one over free space", () => {
    const { container } = render(<Page lock={createMotionLock()} />);
    pointerMove(byId(container, "free"));
    flush();
    expect(count(container)).toBe(1);
  });
});

describe("Wisps: one effect moves at a time", () => {
  it("draws none while the raven or the eyes hold the lock, and some once they let go", () => {
    const lock = createMotionLock();
    const { container } = render(<Page lock={lock} />);
    expect(lock.acquire("raven")).toBe(true);
    pointerMove(window);
    flush();
    expect(count(container)).toBe(0);
    lock.release("raven");
    expect(lock.acquire("eyes")).toBe(true);
    pointerMove(window);
    flush();
    expect(count(container)).toBe(0);
    lock.release("eyes");
    pointerMove(window);
    flush();
    expect(count(container)).toBe(1);
  });

  it("holds the lock while a wisp is alive, so the raven and the eyes wait, and frees it after the last one", () => {
    const lock = createMotionLock();
    const { container } = render(<Page lock={lock} />);
    pointerMove(window);
    flush();
    expect(lock.holder()).toBe("wisps");
    expect(lock.acquire("raven")).toBe(false);
    expect(lock.acquire("eyes")).toBe(false);
    advance(400);
    pointerMove(window);
    flush();
    advance(699);
    expect(count(container)).toBe(1);
    expect(lock.holder()).toBe("wisps");
    advance(1);
    expect(count(container)).toBe(0);
    expect(lock.holder()).toBeNull();
    expect(lock.acquire("raven")).toBe(true);
  });
});

describe("Wisps: cleanup, reduced motion and decoration", () => {
  it("removes its listener, cancels a pending frame, clears timers and frees the lock on unmount", () => {
    const lock = createMotionLock();
    const remove = vi.spyOn(window, "removeEventListener");
    const { unmount } = render(<Page lock={lock} />);
    pointerMove(window);
    flush();
    pointerMove(window);
    expect(frames).toHaveLength(1);
    expect(lock.holder()).toBe("wisps");
    unmount();
    expect(remove.mock.calls.filter(([type]) => type === "pointermove")).toHaveLength(1);
    expect(cancelAnimationFrame).toHaveBeenCalled();
    expect(vi.getTimerCount()).toBe(0);
    expect(lock.holder()).toBeNull();
    pointerMove(window);
    expect(frames).toHaveLength(0);
    remove.mockRestore();
  });

  it("renders nothing and registers no listener when the user prefers reduced motion", () => {
    vi.stubGlobal(
      "matchMedia",
      vi.fn(() => ({ matches: true, addEventListener: vi.fn(), removeEventListener: vi.fn() })),
    );
    const add = vi.spyOn(window, "addEventListener");
    const lock = createMotionLock();
    const { container } = render(<Wisps lock={lock} />);
    expect(container.querySelector(".wisps")).toBeNull();
    expect(add.mock.calls.filter(([type]) => type === "pointermove")).toHaveLength(0);
    pointerMove(window);
    expect(frames).toHaveLength(0);
    add.mockRestore();
  });

  it("is aria-hidden with nothing focusable, whatever is on screen", () => {
    const { container } = render(<Page lock={createMotionLock()} />);
    for (let i = 0; i < 5; i += 1) {
      pointerMove(window, i, i);
      flush();
    }
    const layer = container.querySelector(".wisps");
    expect(layer).toHaveAttribute("aria-hidden", "true");
    expect(layer?.querySelectorAll(".wisp").length).toBeGreaterThan(0);
    expect(layer?.querySelector("a, button, input, [tabindex]")).toBeNull();
  });

  it("sets no timer until a wisp exists", () => {
    render(<Page lock={createMotionLock()} />);
    expect(vi.getTimerCount()).toBe(0);
  });
});

describe("Mist", () => {
  it("is one aria-hidden band with nothing focusable in it", () => {
    const { container } = render(<Mist />);
    const mist = container.querySelector(".mist");
    expect(container.querySelectorAll(".mist")).toHaveLength(1);
    expect(mist).toHaveAttribute("aria-hidden", "true");
    expect(mist?.children).toHaveLength(0);
  });

  it("renders nothing when the user prefers reduced motion", () => {
    vi.stubGlobal(
      "matchMedia",
      vi.fn(() => ({ matches: true, addEventListener: vi.fn(), removeEventListener: vi.fn() })),
    );
    const { container } = render(<Mist />);
    expect(container.firstChild).toBeNull();
  });
});
