import { act, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { copy } from "../copy";
import { LINE_MS, OuijaLoading } from "./OuijaLoading";

function joke(container: HTMLElement): string {
  return container.querySelector(".joke")?.textContent ?? "";
}

function advance(ms: number): void {
  act(() => {
    vi.advanceTimersByTime(ms);
  });
}

beforeEach(() => {
  vi.useFakeTimers();
});

afterEach(() => {
  vi.useRealTimers();
});

describe("OuijaLoading: text and accessibility", () => {
  it("shows Summoning... as visible text that assistive technology can read", () => {
    const { container } = render(<OuijaLoading />);
    const text = screen.getByText(copy.loading);
    expect(text).toBeVisible();
    expect(text.closest("[aria-hidden='true']")).toBeNull();
    expect(container.querySelector(".say")?.textContent).toBe("Summoning...");
  });

  it("shows the kit board and two risers, and hides every one of them from assistive technology", () => {
    const { container } = render(<OuijaLoading />);
    const board = container.querySelector("svg.ouija");
    expect(board).not.toBeNull();
    expect(board).toHaveAttribute("aria-hidden", "true");
    expect(board?.querySelector("g.planchette")).not.toBeNull();
    const risers = container.querySelectorAll(".riser");
    expect(risers).toHaveLength(2);
    for (const riser of risers) {
      expect(riser).toHaveAttribute("aria-hidden", "true");
    }
    expect(container.querySelector(".joke")).toHaveAttribute("aria-hidden", "true");
    for (const svg of container.querySelectorAll("svg")) {
      expect(svg.closest("[aria-hidden='true']")).not.toBeNull();
      expect(svg).toHaveAttribute("focusable", "false");
    }
  });

  it("gives the first riser a speech bubble", () => {
    const { container } = render(<OuijaLoading />);
    const bubbles = container.querySelectorAll(".riser .bubble");
    expect(bubbles).toHaveLength(1);
    expect(bubbles[0]?.textContent).toBe("Rollback's on it!");
    expect((bubbles[0]?.textContent ?? "").split(/\s+/).length).toBeLessThanOrEqual(5);
    expect(container.querySelector(".riser.two .bubble")).toBeNull();
  });

  it("has no role, no live region and nothing focusable", () => {
    const { container } = render(<OuijaLoading />);
    expect(container.querySelectorAll("[role], [aria-live]")).toHaveLength(0);
    expect(container.querySelector("a, button, input, select, textarea, [tabindex]")).toBeNull();
  });
});

describe("OuijaLoading: joke rotation", () => {
  it("starts with the first line and moves on every 2 seconds", () => {
    const { container } = render(<OuijaLoading />);
    expect(LINE_MS).toBe(2000);
    expect(joke(container)).toBe(copy.loadingLines[0]);
    advance(LINE_MS - 1);
    expect(joke(container)).toBe(copy.loadingLines[0]);
    advance(1);
    expect(joke(container)).toBe(copy.loadingLines[1]);
    advance(LINE_MS);
    expect(joke(container)).toBe(copy.loadingLines[2]);
  });

  it("wraps around after the last line", () => {
    const { container } = render(<OuijaLoading />);
    advance(LINE_MS * copy.loadingLines.length);
    expect(joke(container)).toBe(copy.loadingLines[0]);
  });

  it("has five lines, all by Rollback, none about Priya", () => {
    expect(copy.loadingLines).toEqual([
      "Rollback is dusting off the old commits...",
      "Rollback is whispering to the pull requests...",
      "Rollback is knocking three times on the issue tracker...",
      "Rollback is blowing on the Ouija board...",
      "Rollback is asking the review comments to speak up...",
    ]);
    for (const line of copy.loadingLines) {
      expect(line.startsWith("Rollback ")).toBe(true);
      expect(line).not.toMatch(/Priya/);
    }
  });
  it("keeps rotating the text under reduced motion (it is text, not motion)", () => {
    vi.stubGlobal(
      "matchMedia",
      vi.fn(() => ({ matches: true, addEventListener: vi.fn(), removeEventListener: vi.fn() })),
    );
    const { container } = render(<OuijaLoading />);
    advance(LINE_MS);
    expect(joke(container)).toBe(copy.loadingLines[1]);
    vi.unstubAllGlobals();
  });

  it("runs exactly one timer and clears it on unmount", () => {
    const { unmount } = render(<OuijaLoading />);
    expect(vi.getTimerCount()).toBe(1);
    unmount();
    expect(vi.getTimerCount()).toBe(0);
  });
});
