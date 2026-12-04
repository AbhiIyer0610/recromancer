import { render } from "@testing-library/react";
import { useRef } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { Backdrop } from "./components/Backdrop";
import { useSpotlight } from "./spotlight";

let frames: FrameRequestCallback[] = [];

function Probe({ enabled, onRender }: { enabled: boolean; onRender?: () => void }) {
  const ref = useRef<HTMLDivElement | null>(null);
  onRender?.();
  useSpotlight(ref, enabled);
  return <div ref={ref} data-testid="light" />;
}

function move(x: number, y: number): void {
  window.dispatchEvent(new MouseEvent("pointermove", { clientX: x, clientY: y }));
}

function flush(): void {
  const callbacks = frames;
  frames = [];
  for (const callback of callbacks) {
    callback(0);
  }
}

function light(container: HTMLElement): HTMLElement {
  const element = container.querySelector<HTMLElement>("[data-testid='light']");
  if (element === null) {
    throw new Error("probe missing");
  }
  return element;
}

beforeEach(() => {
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
  vi.unstubAllGlobals();
});

describe("useSpotlight", () => {
  it("writes the position once per animation frame, however many events arrive", () => {
    const { container } = render(<Probe enabled />);
    const element = light(container);
    for (let i = 0; i < 25; i += 1) {
      move(10 + i, 20 + i);
    }
    expect(frames).toHaveLength(1);
    expect(element.style.getPropertyValue("--mx")).toBe("");
    flush();
    expect(element.style.getPropertyValue("--mx")).toBe("34px");
    expect(element.style.getPropertyValue("--my")).toBe("44px");
    move(500, 600);
    move(510, 610);
    expect(frames).toHaveLength(1);
    flush();
    expect(element.style.getPropertyValue("--mx")).toBe("510px");
    expect(element.style.getPropertyValue("--my")).toBe("610px");
  });

  it("uses no React state: the component never re-renders", () => {
    const onRender = vi.fn();
    const { container } = render(<Probe enabled onRender={onRender} />);
    const before = onRender.mock.calls.length;
    for (let i = 0; i < 10; i += 1) {
      move(i, i);
      flush();
    }
    expect(onRender.mock.calls.length).toBe(before);
    expect(light(container).style.getPropertyValue("--mx")).toBe("9px");
  });

  it("registers nothing when disabled (reduced motion)", () => {
    const add = vi.spyOn(window, "addEventListener");
    const { container } = render(<Probe enabled={false} />);
    expect(add.mock.calls.filter(([type]) => type === "pointermove")).toHaveLength(0);
    move(100, 100);
    expect(frames).toHaveLength(0);
    expect(light(container).style.getPropertyValue("--mx")).toBe("");
    add.mockRestore();
  });

  it("removes its listener, cancels a pending frame and clears the variables on unmount", () => {
    const remove = vi.spyOn(window, "removeEventListener");
    const { container, unmount } = render(<Probe enabled />);
    const element = light(container);
    move(5, 5);
    flush();
    move(8, 8);
    expect(frames).toHaveLength(1);
    unmount();
    expect(remove.mock.calls.filter(([type]) => type === "pointermove")).toHaveLength(1);
    expect(cancelAnimationFrame).toHaveBeenCalled();
    expect(frames).toHaveLength(0);
    expect(element.style.getPropertyValue("--mx")).toBe("");
    move(50, 50);
    expect(frames).toHaveLength(0);
    remove.mockRestore();
  });

  it("registers a passive listener", () => {
    const add = vi.spyOn(window, "addEventListener");
    render(<Probe enabled />);
    const call = add.mock.calls.find(([type]) => type === "pointermove");
    expect(call?.[2]).toEqual({ passive: true });
    add.mockRestore();
  });
});

describe("Backdrop spotlight", () => {
  it("moves the spotlight element of the backdrop", () => {
    const { container } = render(<Backdrop />);
    const spotlight = container.querySelector<HTMLElement>(".spotlight");
    move(321, 123);
    flush();
    expect(spotlight?.style.getPropertyValue("--mx")).toBe("321px");
    expect(spotlight?.style.getPropertyValue("--my")).toBe("123px");
  });

  it("keeps the spotlight still under reduced motion", () => {
    vi.stubGlobal(
      "matchMedia",
      vi.fn(() => ({ matches: true, addEventListener: vi.fn(), removeEventListener: vi.fn() })),
    );
    const { container } = render(<Backdrop />);
    move(321, 123);
    expect(frames).toHaveLength(0);
    expect(container.querySelector<HTMLElement>(".spotlight")?.style.getPropertyValue("--mx")).toBe("");
  });
});
