import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import { createSoundController } from "./audio/sound";
import { copy } from "./copy";
import { abstainedBody, answeredBody, jsonResponse } from "./test/fixtures";
import { FakeAudioContext, FakeAudioContextClass } from "./test/fakeAudio";
import { apiWith, deferred, mockFetch } from "./test/helpers";

function soundWithFake(reduced = false) {
  return createSoundController({
    audioContext: FakeAudioContextClass,
    reducedMotion: () => reduced,
    random: () => 0.5,
  });
}

function toggle(name: "Sound off" | "Sound on"): HTMLElement {
  return screen.getByRole("button", { name });
}

function questionInput(): HTMLInputElement {
  return screen.getByLabelText(copy.questionLabel);
}

function context(): FakeAudioContext {
  const created = FakeAudioContext.instances[0];
  if (created === undefined) {
    throw new Error("no AudioContext was created");
  }
  return created;
}

beforeEach(() => {
  FakeAudioContext.reset();
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("Sound_Toggle", () => {
  it("defaults to off, enabled, and creates no AudioContext until it is activated", () => {
    render(<App api={apiWith(mockFetch(() => Promise.resolve(jsonResponse(abstainedBody()))))} sound={soundWithFake()} />);
    expect(toggle("Sound off")).toBeEnabled();
    expect(screen.queryByRole("button", { name: "Sound on" })).not.toBeInTheDocument();
    expect(FakeAudioContext.instances).toHaveLength(0);
  });

  it("turns on and off, creating one AudioContext on the first click only", async () => {
    const user = userEvent.setup();
    render(<App api={apiWith(mockFetch(() => Promise.resolve(jsonResponse(abstainedBody()))))} sound={soundWithFake()} />);
    await user.click(toggle("Sound off"));
    expect(toggle("Sound on")).toBeInTheDocument();
    expect(FakeAudioContext.instances).toHaveLength(1);
    await user.click(toggle("Sound on"));
    expect(toggle("Sound off")).toBeInTheDocument();
    await user.click(toggle("Sound off"));
    expect(FakeAudioContext.instances).toHaveLength(1);
  });

  it("works from the keyboard", async () => {
    const user = userEvent.setup();
    render(<App api={apiWith(mockFetch(() => Promise.resolve(jsonResponse(abstainedBody()))))} sound={soundWithFake()} />);
    toggle("Sound off").focus();
    await user.keyboard("{Enter}");
    expect(toggle("Sound on")).toHaveFocus();
    await user.keyboard(" ");
    expect(toggle("Sound off")).toHaveFocus();
  });

  it("uses no storage", async () => {
    const setItem = vi.spyOn(Storage.prototype, "setItem");
    const user = userEvent.setup();
    render(<App api={apiWith(mockFetch(() => Promise.resolve(jsonResponse(abstainedBody()))))} sound={soundWithFake()} />);
    await user.click(toggle("Sound off"));
    await user.click(toggle("Sound on"));
    expect(setItem).not.toHaveBeenCalled();
    expect(document.cookie).toBe("");
  });

  it("is disabled, with a hidden explanation, when there is no AudioContext (jsdom)", async () => {
    const user = userEvent.setup();
    render(<App api={apiWith(mockFetch(() => Promise.resolve(jsonResponse(abstainedBody()))))} />);
    const button = toggle("Sound off");
    expect(button).toBeDisabled();
    expect(button).toHaveAccessibleDescription(copy.soundUnavailable);
    await user.click(button);
    expect(toggle("Sound off")).toBeInTheDocument();
  });

  it("is disabled, and sound stays off, when the user prefers reduced motion", async () => {
    vi.stubGlobal(
      "matchMedia",
      vi.fn(() => ({ matches: true, addEventListener: vi.fn(), removeEventListener: vi.fn() })),
    );
    const user = userEvent.setup();
    const controller = createSoundController({ audioContext: FakeAudioContextClass });
    render(<App api={apiWith(mockFetch(() => Promise.resolve(jsonResponse(abstainedBody()))))} sound={controller} />);
    expect(toggle("Sound off")).toBeDisabled();
    await user.click(toggle("Sound off"));
    expect(FakeAudioContext.instances).toHaveLength(0);
    expect(controller.turnOn()).toBe(false);
  });
});

describe("sound during a conversation", () => {
  async function ask(user: ReturnType<typeof userEvent.setup>, text = "why?") {
    await user.type(questionInput(), `${text}{Enter}`);
  }

  it("plays nothing while sound is off", async () => {
    const user = userEvent.setup();
    render(<App api={apiWith(mockFetch(() => Promise.resolve(jsonResponse(answeredBody()))))} sound={soundWithFake()} />);
    await ask(user);
    await screen.findByRole("heading", { name: copy.answerHeading });
    expect(FakeAudioContext.instances).toHaveLength(0);
  });

  it("creaks while pending, then chimes when an answer arrives (and the creak is stopped)", async () => {
    const pending = deferred<Response>();
    const user = userEvent.setup();
    render(<App api={apiWith(mockFetch(() => pending.promise))} sound={soundWithFake()} />);
    await user.click(toggle("Sound off"));
    await ask(user);
    const creak = context().oscillators[0];
    expect(creak?.type).toBe("sawtooth");
    expect(creak?.started).toHaveLength(1);
    pending.resolve(jsonResponse(answeredBody()));
    await screen.findByRole("heading", { name: copy.answerHeading });
    expect(creak?.stopped.length).toBeGreaterThan(1);
    const sines = context().oscillators.filter((osc) => osc.type === "sine");
    expect(sines).toHaveLength(2);
  });

  it("whooshes on an abstention", async () => {
    const user = userEvent.setup();
    render(<App api={apiWith(mockFetch(() => Promise.resolve(jsonResponse(abstainedBody()))))} sound={soundWithFake()} />);
    await user.click(toggle("Sound off"));
    await ask(user);
    await waitFor(() => {
      expect(context().bufferSources).toHaveLength(1);
    });
  });

  it("thumps on an error", async () => {
    const user = userEvent.setup();
    render(
      <App
        api={apiWith(mockFetch(() => Promise.resolve(new Response("x", { status: 500 }))))}
        sound={soundWithFake()}
      />,
    );
    await user.click(toggle("Sound off"));
    await ask(user);
    await screen.findByRole("button", { name: copy.retry });
    const lows = context().oscillators.filter((osc) => osc.frequency.values.includes(45));
    expect(lows).toHaveLength(1);
  });

  it("stops every sound and closes the context on unmount", async () => {
    const pending = deferred<Response>();
    const user = userEvent.setup();
    const { unmount } = render(<App api={apiWith(mockFetch(() => pending.promise))} sound={soundWithFake()} />);
    await user.click(toggle("Sound off"));
    await ask(user);
    const ctx = context();
    const sources = ctx.sources;
    expect(sources.length).toBeGreaterThan(0);
    unmount();
    expect(ctx.closeCalls).toBe(1);
    for (const source of sources) {
      expect(source.stopped.length).toBeGreaterThan(1);
    }
  });
});
