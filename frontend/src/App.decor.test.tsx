import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import { copy } from "./copy";
import { abstainedBody, answeredBody, jsonResponse } from "./test/fixtures";
import { apiWith, deferred, mockFetch } from "./test/helpers";

const FOCUSABLE = "a[href], button, input, select, textarea, summary, [tabindex], [contenteditable]";

/** Decoration must never take focus: nothing focusable may sit inside an aria-hidden element. */
function expectNoFocusableInsideHidden(where: string): void {
  for (const hidden of document.querySelectorAll("[aria-hidden='true']")) {
    expect(hidden.matches(FOCUSABLE), `${where}: a hidden element is focusable`).toBe(false);
    expect(hidden.querySelector(FOCUSABLE), `${where}: focusable element inside a hidden one`).toBeNull();
  }
}

function expectEverySvgHidden(where: string): void {
  const svgs = document.querySelectorAll("svg");
  expect(svgs.length, `${where}: no SVG at all`).toBeGreaterThan(0);
  for (const svg of svgs) {
    expect(svg.closest("[aria-hidden='true']"), `${where}: an SVG is exposed`).not.toBeNull();
  }
}

function questionInput(): HTMLInputElement {
  return screen.getByLabelText(copy.questionLabel);
}

beforeEach(() => {
  vi.useRealTimers();
});

afterEach(() => {
  vi.useRealTimers();
});

describe("decoration in every view (Requirement 8.17)", () => {
  it("is hidden and unfocusable in the empty, loading, answered, abstained, error, how and case views", async () => {
    const first = deferred<Response>();
    const queue: (() => Promise<Response>)[] = [
      () => first.promise,
      () => Promise.resolve(jsonResponse(abstainedBody())),
      () => Promise.resolve(new Response("x", { status: 500 })),
    ];
    const fetchMock = mockFetch(() => (queue.shift() ?? (() => Promise.reject(new Error("none"))))());
    const user = userEvent.setup();
    render(<App api={apiWith(fetchMock)} />);

    expectEverySvgHidden("empty");
    expectNoFocusableInsideHidden("empty");

    await user.type(questionInput(), "a{Enter}");
    expectEverySvgHidden("loading");
    expectNoFocusableInsideHidden("loading");

    first.resolve(jsonResponse(answeredBody()));
    await screen.findByRole("heading", { name: copy.answerHeading });
    expectEverySvgHidden("answered");
    expectNoFocusableInsideHidden("answered");

    await user.type(questionInput(), " b{Enter}");
    await screen.findByRole("button", { name: copy.abstainedAgain });
    expectEverySvgHidden("abstained");
    expectNoFocusableInsideHidden("abstained");

    await user.click(screen.getByRole("button", { name: copy.abstainedAgain }));
    await user.type(questionInput(), " c{Enter}");
    await screen.findByRole("button", { name: copy.retry });
    expectEverySvgHidden("error");
    expectNoFocusableInsideHidden("error");

    await user.click(screen.getByRole("button", { name: copy.navHow }));
    expectEverySvgHidden("how");
    expectNoFocusableInsideHidden("how");
    await user.click(screen.getByRole("button", { name: copy.navCase }));
    expectEverySvgHidden("case");
    expectNoFocusableInsideHidden("case");
  });

  it("keeps floaters hidden and unfocusable once some have appeared", () => {
    vi.useFakeTimers();
    render(<App api={apiWith(mockFetch(() => Promise.resolve(jsonResponse(abstainedBody()))))} />);
    act(() => {
      vi.advanceTimersByTime(120_000);
    });
    expect(document.querySelectorAll(".floaters svg").length).toBeGreaterThan(0);
    expectEverySvgHidden("floaters");
    expectNoFocusableInsideHidden("floaters");
  });

  it("tabs only through controls: never into the backdrop, scenery, floaters or risers", async () => {
    const user = userEvent.setup();
    render(<App api={apiWith(mockFetch(() => Promise.resolve(jsonResponse(abstainedBody()))))} />);
    const seen: Element[] = [];
    for (let step = 0; step < 14; step += 1) {
      await user.tab();
      if (document.activeElement !== null) {
        seen.push(document.activeElement);
      }
    }
    expect(seen.length).toBeGreaterThan(8);
    for (const element of seen) {
      expect(element.closest(".backdrop, .floaters, .riser, .scenery, .epi, .hero .hg"), element.outerHTML.slice(0, 80)).toBeNull();
      expect(element.closest("[aria-hidden='true']")).toBeNull();
    }
  });

  it("gives the pointer no decorative target: layers carry the classes the stylesheet makes pointer-transparent", () => {
    const { container } = render(<App api={apiWith(mockFetch(() => Promise.resolve(jsonResponse(abstainedBody()))))} />);
    for (const selector of [".sky", ".stars", ".fog", ".spotlight", ".scenery"]) {
      expect(container.querySelector(`.backdrop ${selector}`), selector).not.toBeNull();
    }
  });
});
