import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import { copy } from "./copy";
import { EXAMPLE_QUESTIONS } from "./examples";
import { FakeAudioContext } from "./test/fakeAudio";
import { abstainedBody, answeredBody, jsonResponse } from "./test/fixtures";
import { apiWith, deferred, fakeSound, mockFetch } from "./test/helpers";

type User = ReturnType<typeof userEvent.setup>;

function nav(name: string): HTMLElement {
  return within(screen.getByRole("navigation", { name: copy.navLabel })).getByRole("button", { name });
}

function questionInput(): HTMLInputElement {
  return screen.getByLabelText(copy.questionLabel);
}

async function ask(user: User, text = "why?"): Promise<void> {
  await user.type(questionInput(), `${text}{Enter}`);
}

function exampleButton(): HTMLElement | null {
  return screen.queryByRole("button", { name: EXAMPLE_QUESTIONS[0] ?? "" });
}

function currentPages(): string[] {
  return within(screen.getByRole("navigation", { name: copy.navLabel }))
    .getAllByRole("button")
    .filter((button) => button.getAttribute("aria-current") === "page")
    .map((button) => button.textContent ?? "");
}

function expectOneH1AndOneLabel(where: string): void {
  expect(screen.getAllByRole("heading", { level: 1 }), `${where}: h1`).toHaveLength(1);
  expect(screen.getAllByText(copy.reconstructionLabel), `${where}: label`).toHaveLength(1);
}

beforeEach(() => {
  FakeAudioContext.reset();
});

afterEach(() => {
  vi.restoreAllMocks();
});

describe("navigation: structure", () => {
  it("shows the brand, Home, How it works, Case file and the Sound_Toggle, with Home current", () => {
    render(<App api={apiWith(mockFetch(() => Promise.resolve(jsonResponse(abstainedBody()))))} />);
    const buttons = within(screen.getByRole("navigation", { name: copy.navLabel }))
      .getAllByRole("button")
      .map((button) => button.textContent);
    expect(buttons).toEqual(["Recromancer", "Home", "How it works", "Case file", "Sound off"]);
    expect(currentPages()).toEqual(["Home"]);
  });

  it("starts at Home with the Empty_State after a reload, whatever page was open", async () => {
    const user = userEvent.setup();
    const api = apiWith(mockFetch(() => Promise.resolve(jsonResponse(abstainedBody()))));
    const first = render(<App api={api} />);
    await user.click(nav("Case file"));
    expect(currentPages()).toEqual(["Case file"]);
    first.unmount();
    render(<App api={api} />);
    expect(currentPages()).toEqual(["Home"]);
    expect(exampleButton()).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Case file" })).not.toBeInTheDocument();
  });

  it("uses no URL routing, history entry or storage", async () => {
    const push = vi.spyOn(window.history, "pushState");
    const replace = vi.spyOn(window.history, "replaceState");
    const setItem = vi.spyOn(Storage.prototype, "setItem");
    const hash = window.location.hash;
    const href = window.location.href;
    const user = userEvent.setup();
    render(<App api={apiWith(mockFetch(() => Promise.resolve(jsonResponse(abstainedBody()))))} />);
    await user.click(nav("How it works"));
    await user.click(screen.getByRole("button", { name: copy.back }));
    await user.click(nav("Case file"));
    await user.click(nav("Home"));
    expect(push).not.toHaveBeenCalled();
    expect(replace).not.toHaveBeenCalled();
    expect(setItem).not.toHaveBeenCalled();
    expect(window.location.hash).toBe(hash);
    expect(window.location.href).toBe(href);
    expect(document.cookie).toBe("");
  });
});

describe("navigation: panels", () => {
  it("opens How it works, moves aria-current, removes the question box and focuses the heading", async () => {
    const user = userEvent.setup();
    render(<App api={apiWith(mockFetch(() => Promise.resolve(jsonResponse(abstainedBody()))))} />);
    await user.click(nav("How it works"));
    expect(screen.getByRole("heading", { level: 1, name: "How it works" })).toHaveFocus();
    expect(currentPages()).toEqual(["How it works"]);
    expect(screen.queryByLabelText(copy.questionLabel)).not.toBeInTheDocument();
    expect(screen.getAllByRole("listitem")).toHaveLength(4);
    expect(screen.getByRole("button", { name: copy.back })).toBeInTheDocument();
  });

  it("opens the Case file with the fictional notice", async () => {
    const user = userEvent.setup();
    render(<App api={apiWith(mockFetch(() => Promise.resolve(jsonResponse(abstainedBody()))))} />);
    await user.click(nav("Case file"));
    expect(screen.getByRole("heading", { level: 1, name: "Case file" })).toHaveFocus();
    expect(currentPages()).toEqual(["Case file"]);
    expect(screen.getByText(/Priya Raman is fictional/)).toBeInTheDocument();
    expect(screen.getByText(/31 items/)).toBeInTheDocument();
  });

  it("switches from one panel to the other", async () => {
    const user = userEvent.setup();
    render(<App api={apiWith(mockFetch(() => Promise.resolve(jsonResponse(abstainedBody()))))} />);
    await user.click(nav("How it works"));
    await user.click(nav("Case file"));
    expect(currentPages()).toEqual(["Case file"]);
    expect(screen.queryByRole("heading", { name: "How it works" })).not.toBeInTheDocument();
  });

  it("Back to the seance returns to Home as it was (the answer is still there) and refocuses the opener", async () => {
    const user = userEvent.setup();
    render(<App api={apiWith(mockFetch(() => Promise.resolve(jsonResponse(answeredBody()))))} />);
    await ask(user, "redis?");
    await screen.findByRole("heading", { name: copy.answerHeading });
    await user.click(nav("How it works"));
    expect(screen.queryByRole("heading", { name: copy.answerHeading })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: copy.back }));
    expect(screen.getByRole("heading", { name: copy.answerHeading })).toBeInTheDocument();
    expect(questionInput().value).toBe("redis?");
    expect(currentPages()).toEqual(["Home"]);
    expect(nav("How it works")).toHaveFocus();
  });

  it("returns focus to the Case file button after Back from the Case file", async () => {
    const user = userEvent.setup();
    render(<App api={apiWith(mockFetch(() => Promise.resolve(jsonResponse(abstainedBody()))))} />);
    await user.click(nav("Case file"));
    await user.click(screen.getByRole("button", { name: copy.back }));
    expect(nav("Case file")).toHaveFocus();
    expect(exampleButton()).toBeInTheDocument();
  });

  it("leaves a pending request untouched while a panel is open, and shows the answer on Back", async () => {
    const pending = deferred<Response>();
    const fetchMock = mockFetch(() => pending.promise);
    const user = userEvent.setup();
    render(<App api={apiWith(fetchMock)} />);
    await ask(user);
    await user.click(nav("Case file"));
    pending.resolve(jsonResponse(answeredBody()));
    await user.click(screen.getByRole("button", { name: copy.back }));
    expect(await screen.findByRole("heading", { name: copy.answerHeading })).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("works with the keyboard alone: Tab to the button, Enter opens, Tab to Back, Enter returns", async () => {
    const user = userEvent.setup();
    render(<App api={apiWith(mockFetch(() => Promise.resolve(jsonResponse(abstainedBody()))))} />);
    await user.tab();
    expect(nav("Recromancer")).toHaveFocus();
    await user.tab();
    expect(nav("Home")).toHaveFocus();
    await user.tab();
    expect(nav("How it works")).toHaveFocus();
    await user.keyboard("{Enter}");
    expect(screen.getByRole("heading", { level: 1, name: "How it works" })).toHaveFocus();
    await user.tab();
    expect(screen.getByRole("button", { name: copy.back })).toHaveFocus();
    await user.keyboard(" ");
    expect(nav("How it works")).toHaveFocus();
    expect(currentPages()).toEqual(["Home"]);
  });
});

describe("navigation: Home", () => {
  it("aborts the pending request and shows the Empty_State, keeping what was typed", async () => {
    let signal: AbortSignal | null | undefined;
    const pending = deferred<Response>();
    const fetchMock = mockFetch((_url, init) => {
      signal = init.signal;
      return pending.promise;
    });
    const user = userEvent.setup();
    render(<App api={apiWith(fetchMock)} />);
    await ask(user, "slow question");
    expect(screen.getAllByText(copy.loading).length).toBeGreaterThan(0);
    expect(signal?.aborted).toBe(false);

    await user.click(nav("Home"));
    expect(signal?.aborted).toBe(true);
    expect(screen.queryByText(copy.loading)).not.toBeInTheDocument();
    expect(exampleButton()).toBeInTheDocument();
    expect(questionInput()).toBeEnabled();
    expect(questionInput().value).toBe("slow question");
    expect(currentPages()).toEqual(["Home"]);

    // A response that arrives after Home changes nothing.
    pending.resolve(jsonResponse(answeredBody()));
    await Promise.resolve();
    expect(screen.queryByRole("heading", { name: copy.answerHeading })).not.toBeInTheDocument();
    expect(exampleButton()).toBeInTheDocument();
  });

  it("works from the brand button too, and a new question can be asked straight away", async () => {
    const first = deferred<Response>();
    let calls = 0;
    const fetchMock = mockFetch(() => {
      calls += 1;
      return calls === 1 ? first.promise : Promise.resolve(jsonResponse(abstainedBody()));
    });
    const user = userEvent.setup();
    render(<App api={apiWith(fetchMock)} />);
    await ask(user, "one");
    await user.click(nav("Recromancer"));
    expect(exampleButton()).toBeInTheDocument();
    await user.click(questionInput());
    await user.keyboard("{Enter}");
    await screen.findByRole("button", { name: copy.abstainedAgain });
    expect(fetchMock).toHaveBeenCalledTimes(2);
    // The first, aborted request finishing late must not clear the flag of the second.
    first.resolve(jsonResponse(answeredBody()));
    await Promise.resolve();
    expect(screen.getByRole("button", { name: copy.abstainedAgain })).toBeInTheDocument();
  });

  it("resets the answered, abstained, error and cleared views to the Empty_State", async () => {
    const queue: (() => Promise<Response>)[] = [
      () => Promise.resolve(jsonResponse(answeredBody())),
      () => Promise.resolve(jsonResponse(abstainedBody())),
      () => Promise.resolve(new Response("x", { status: 500 })),
    ];
    const fetchMock = mockFetch(() => (queue.shift() ?? (() => Promise.reject(new Error("none"))))());
    const user = userEvent.setup();
    render(<App api={apiWith(fetchMock)} />);

    await ask(user, "a");
    await screen.findByRole("heading", { name: copy.answerHeading });
    await user.click(nav("Home"));
    expect(exampleButton()).toBeInTheDocument();

    await ask(user, " b");
    await screen.findByRole("button", { name: copy.abstainedAgain });
    await user.click(nav("Home"));
    expect(exampleButton()).toBeInTheDocument();

    await ask(user, " c");
    await screen.findByRole("button", { name: copy.retry });
    await user.click(nav("Home"));
    expect(exampleButton()).toBeInTheDocument();
  });

  it("clears the live region and stops a creak that is playing", async () => {
    const pending = deferred<Response>();
    const sound = fakeSound();
    const user = userEvent.setup();
    render(<App api={apiWith(mockFetch(() => pending.promise))} sound={sound} />);
    await user.click(nav("Sound off"));
    await ask(user);
    const creak = FakeAudioContext.instances[0]?.oscillators[0];
    expect(creak?.stopped).toHaveLength(1);
    await user.click(nav("Home"));
    expect(creak?.stopped.length).toBeGreaterThan(1);
    expect(screen.getByRole("status")).toBeEmptyDOMElement();
    expect(nav("Sound on")).toBeInTheDocument();
  });
});

describe("one h1 and one Reconstruction_Label in every view", () => {
  it("holds in the empty, loading, answered, abstained, cleared, error, how and case views", async () => {
    const first = deferred<Response>();
    const queue: (() => Promise<Response>)[] = [
      () => first.promise,
      () => Promise.resolve(jsonResponse(abstainedBody())),
      () => Promise.resolve(new Response("x", { status: 500 })),
    ];
    const fetchMock = mockFetch(() => (queue.shift() ?? (() => Promise.reject(new Error("none"))))());
    const user = userEvent.setup();
    render(<App api={apiWith(fetchMock)} />);

    expectOneH1AndOneLabel("empty");
    await ask(user, "a");
    expectOneH1AndOneLabel("loading");
    first.resolve(jsonResponse(answeredBody()));
    await screen.findByRole("heading", { name: copy.answerHeading });
    expectOneH1AndOneLabel("answered");

    await ask(user, " b");
    await screen.findByRole("button", { name: copy.abstainedAgain });
    expectOneH1AndOneLabel("abstained");
    await user.click(screen.getByRole("button", { name: copy.abstainedAgain }));
    expectOneH1AndOneLabel("cleared");

    await ask(user, " c");
    await screen.findByRole("button", { name: copy.retry });
    expectOneH1AndOneLabel("error");

    await user.click(nav("How it works"));
    expectOneH1AndOneLabel("how");
    await user.click(nav("Case file"));
    expectOneH1AndOneLabel("case");
    await user.click(nav("Home"));
    await waitFor(() => {
      expectOneH1AndOneLabel("home again");
    });
  });
});
