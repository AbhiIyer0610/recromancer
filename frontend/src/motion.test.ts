import { act, renderHook } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { prefersReducedMotion, usePrefersReducedMotion } from "./motion";

type Listener = () => void;

function stubMatchMedia(initial: boolean) {
  const listeners = new Set<Listener>();
  const query = {
    matches: initial,
    addEventListener: vi.fn((_type: string, listener: Listener) => listeners.add(listener)),
    removeEventListener: vi.fn((_type: string, listener: Listener) => listeners.delete(listener)),
  };
  const matchMedia = vi.fn(() => query);
  vi.stubGlobal("matchMedia", matchMedia);
  return {
    query,
    matchMedia,
    listeners,
    change(value: boolean) {
      query.matches = value;
      for (const listener of [...listeners]) {
        listener();
      }
    },
  };
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("prefersReducedMotion", () => {
  it("is false when matchMedia does not exist (jsdom)", () => {
    expect(typeof window.matchMedia).not.toBe("function");
    expect(prefersReducedMotion()).toBe(false);
  });

  it("asks for the reduce preference and returns the answer", () => {
    const stub = stubMatchMedia(true);
    expect(prefersReducedMotion()).toBe(true);
    expect(stub.matchMedia).toHaveBeenCalledWith("(prefers-reduced-motion: reduce)");
    stub.query.matches = false;
    expect(prefersReducedMotion()).toBe(false);
  });
});

describe("usePrefersReducedMotion", () => {
  it("is false without matchMedia", () => {
    const { result } = renderHook(() => usePrefersReducedMotion());
    expect(result.current).toBe(false);
  });

  it("starts from the current setting and follows changes", () => {
    const stub = stubMatchMedia(false);
    const { result } = renderHook(() => usePrefersReducedMotion());
    expect(result.current).toBe(false);
    act(() => {
      stub.change(true);
    });
    expect(result.current).toBe(true);
    act(() => {
      stub.change(false);
    });
    expect(result.current).toBe(false);
  });

  it("removes its listener on unmount", () => {
    const stub = stubMatchMedia(false);
    const { unmount } = renderHook(() => usePrefersReducedMotion());
    expect(stub.listeners.size).toBe(1);
    unmount();
    expect(stub.listeners.size).toBe(0);
  });
});
