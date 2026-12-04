import { act, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import { copy } from "./copy";
import { abstainedBody, answeredBody, jsonResponse } from "./test/fixtures";
import { FakeAudioContext } from "./test/fakeAudio";
import { apiWith, deferred, fakeSound, mockFetch } from "./test/helpers";

const TOUCHES = ".mist, .wisps, .wisp, .eyes, .raven, .boo, .floaters, .sail, .bat";

function questionInput(): HTMLInputElement {
  return screen.getByLabelText(copy.questionLabel);
}

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("the mist (Requirement 9.7e)", () => {
  it("drifts under the answer card only while an answer is shown", async () => {
    const queue: (() => Promise<Response>)[] = [
      () => Promise.resolve(jsonResponse(answeredBody())),
      () => Promise.resolve(jsonResponse(abstainedBody())),
      () => Promise.resolve(new Response("x", { status: 500 })),
    ];
    const fetchMock = mockFetch(() => (queue.shift() ?? (() => Promise.reject(new Error("none"))))());
    const user = userEvent.setup();
    const { container } = render(<App api={apiWith(fetchMock)} />);

    expect(container.querySelectorAll(".mist")).toHaveLength(0);
    await user.type(questionInput(), "a{Enter}");
    await screen.findByRole("heading", { name: copy.answerHeading });
    expect(container.querySelectorAll(".mist")).toHaveLength(1);
    const mist = container.querySelector(".mist");
    const card = container.querySelector(".answer-card");
    expect(mist).toHaveAttribute("aria-hidden", "true");
    expect(card?.contains(mist)).toBe(false);
    expect(card !== null && mist !== null && (card.compareDocumentPosition(mist) & Node.DOCUMENT_POSITION_FOLLOWING) !== 0).toBe(true);

    await user.type(questionInput(), " b{Enter}");
    await screen.findByRole("button", { name: copy.abstainedAgain });
    expect(container.querySelectorAll(".mist")).toHaveLength(0);

    await user.click(screen.getByRole("button", { name: copy.abstainedAgain }));
    await user.type(questionInput(), " c{Enter}");
    await screen.findByRole("button", { name: copy.retry });
    expect(container.querySelectorAll(".mist")).toHaveLength(0);
  });

  it("is gone while a question is pending, after Home, and on the other pages", async () => {
    const pending = deferred<Response>();
    let calls = 0;
    const fetchMock = mockFetch(() => {
      calls += 1;
      return calls === 1 ? Promise.resolve(jsonResponse(answeredBody())) : pending.promise;
    });
    const user = userEvent.setup();
    const { container } = render(<App api={apiWith(fetchMock)} />);
    await user.type(questionInput(), "a{Enter}");
    await screen.findByRole("heading", { name: copy.answerHeading });
    expect(container.querySelectorAll(".mist")).toHaveLength(1);

    await user.click(screen.getByRole("button", { name: copy.navHow }));
    expect(container.querySelectorAll(".mist")).toHaveLength(0);
    await user.click(screen.getByRole("button", { name: copy.back }));
    expect(container.querySelectorAll(".mist")).toHaveLength(1);

    await user.click(screen.getByRole("button", { name: copy.navHome }));
    expect(container.querySelectorAll(".mist")).toHaveLength(0);

    await user.type(questionInput(), " again{Enter}");
    expect(container.querySelectorAll(".mist")).toHaveLength(0);
  });

  it("is not shown when the user prefers reduced motion", async () => {
    vi.stubGlobal(
      "matchMedia",
      vi.fn(() => ({ matches: true, addEventListener: vi.fn(), removeEventListener: vi.fn() })),
    );
    const user = userEvent.setup();
    const { container } = render(<App api={apiWith(mockFetch(() => Promise.resolve(jsonResponse(answeredBody()))))} />);
    await user.type(questionInput(), "a{Enter}");
    await screen.findByRole("heading", { name: copy.answerHeading });
    expect(container.querySelectorAll(".mist")).toHaveLength(0);
  });
});

describe("restraint (Requirement 9.8)", () => {
  it("puts nothing new inside the answer card, the question box or the nav", async () => {
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout", "setInterval", "clearInterval"] });
    const { container } = render(<App api={apiWith(mockFetch(() => Promise.resolve(jsonResponse(answeredBody()))))} />);
    fireEvent.change(questionInput(), { target: { value: "a" } });
    const form = container.querySelector("form");
    if (form === null) {
      throw new Error("form missing");
    }
    fireEvent.submit(form);
    // Fake timers: let the answer arrive without waitFor, then let the raven, the eyes and floaters appear.
    await act(async () => {
      await vi.advanceTimersByTimeAsync(50);
    });
    expect(screen.getByRole("heading", { name: copy.answerHeading })).toBeInTheDocument();
    await act(async () => {
      await vi.advanceTimersByTimeAsync(90_000);
    });
    for (const selector of [".answer-card", ".ask", ".nav"]) {
      const element = container.querySelector(selector);
      expect(element, selector).not.toBeNull();
      expect(element?.querySelector(TOUCHES), `${selector} contains a decoration`).toBeNull();
    }
    expect(container.querySelector(".nav")?.querySelectorAll("svg")).toHaveLength(1);
  });

  it("keeps the raven still and shows none of the other touches under reduced motion", async () => {
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout", "setInterval", "clearInterval"] });
    vi.stubGlobal(
      "matchMedia",
      vi.fn(() => ({ matches: true, addEventListener: vi.fn(), removeEventListener: vi.fn() })),
    );
    const { container } = render(<App api={apiWith(mockFetch(() => Promise.resolve(jsonResponse(answeredBody()))))} />);
    act(() => {
      vi.advanceTimersByTime(120_000);
    });
    expect(container.querySelector(".tree .raven svg")).not.toBeNull();
    expect(container.querySelector(".tree .raven svg.turning")).toBeNull();
    for (const selector of [".eyes", ".wisps", ".wisp", ".floaters", ".boo", ".mist"]) {
      expect(container.querySelector(selector), selector).toBeNull();
    }
  });
});

describe("popping a floating ghost (Requirement 9.7d)", () => {
  /** Fake timers, Math.random fixed at 0 (a ghost after 6 s), and a ghost on screen. */
  function setup(soundOn: boolean) {
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout", "setInterval", "clearInterval"] });
    vi.spyOn(Math, "random").mockReturnValue(0);
    FakeAudioContext.reset();
    const view = render(
      <App api={apiWith(mockFetch(() => Promise.resolve(jsonResponse(abstainedBody()))))} sound={fakeSound()} />,
    );
    if (soundOn) {
      fireEvent.click(screen.getByRole("button", { name: copy.soundOff }));
    }
    act(() => {
      vi.advanceTimersByTime(6000);
    });
    const body = view.container.querySelector(".floater path.g-body");
    expect(body).not.toBeNull();
    return { ...view, body: body as Element };
  }

  it("plays the chime, shows Boo! and removes the ghost when sound is on", () => {
    const { container, body } = setup(true);
    expect(FakeAudioContext.instances).toHaveLength(1);
    expect(FakeAudioContext.instances[0]?.oscillators).toHaveLength(0);
    fireEvent.click(body);
    const oscillators = FakeAudioContext.instances[0]?.oscillators ?? [];
    expect(oscillators.map((osc) => osc.type)).toEqual(["sine", "sine"]);
    expect(oscillators.map((osc) => osc.frequency.value)).toEqual([880, 1318.5]);
    expect(container.querySelector(".boo")?.textContent).toBe("Boo!");
    expect(container.querySelectorAll(".floater")).toHaveLength(0);
  });

  it("still pops, but plays nothing and creates no AudioContext, when sound is off", () => {
    const { container, body } = setup(false);
    fireEvent.click(body);
    expect(container.querySelector(".boo")?.textContent).toBe("Boo!");
    expect(container.querySelectorAll(".floater")).toHaveLength(0);
    expect(FakeAudioContext.instances).toHaveLength(0);
  });

  it("plays nothing after sound was turned off again", () => {
    const { body } = setup(true);
    fireEvent.click(screen.getByRole("button", { name: copy.soundOn }));
    fireEvent.click(body);
    expect(FakeAudioContext.instances[0]?.oscillators).toHaveLength(0);
  });
});