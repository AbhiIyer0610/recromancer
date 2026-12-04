import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import App from "./App";
import { copy } from "./copy";
import { EXAMPLE_QUESTIONS } from "./examples";
import { abstainedBody, answeredBody, evidenceBody, jsonResponse } from "./test/fixtures";
import { apiWith, calledUrls, deferred, mockFetch } from "./test/helpers";

function questionInput(): HTMLInputElement {
  return screen.getByLabelText(copy.questionLabel);
}

/** Queries limited to the Result_Area, so the live region's copy of a card's text does not count. */
function inResult() {
  const area = document.querySelector<HTMLElement>(".result-area");
  if (area === null) {
    throw new Error("Result_Area missing");
  }
  return within(area);
}

function liveRegion(): HTMLElement {
  return screen.getByRole("status");
}

function labelCount(): number {
  return screen.queryAllByText(copy.reconstructionLabel).length;
}

describe("App initial view", () => {
  it("shows the nav brand, the hero, tagline, label chip and four gravestones", () => {
    const fetchMock = mockFetch(() => Promise.resolve(jsonResponse(abstainedBody())));
    const { container } = render(<App api={apiWith(fetchMock)} />);
    expect(screen.getByRole("heading", { level: 1, name: "Who you gonna call? Priya's ghost." })).toBeInTheDocument();
    expect(container.querySelector("svg.brand-ghost")).not.toBeNull();
    expect(container.querySelector(".hero svg")).not.toBeNull();
    expect(container.querySelector(".chip")?.textContent).toBe(copy.reconstructionLabel);
    expect(screen.getByText(copy.tagline)).toBeInTheDocument();
    expect(labelCount()).toBe(1);
    const examples = EXAMPLE_QUESTIONS.map((question) => screen.getByRole("button", { name: question }));
    expect(examples).toHaveLength(4);
    expect(fetchMock).not.toHaveBeenCalled();
  });
});

describe("App asking", () => {
  it("puts an example in the input and submits it once", async () => {
    const fetchMock = mockFetch(() => Promise.resolve(jsonResponse(abstainedBody())));
    const user = userEvent.setup();
    render(<App api={apiWith(fetchMock)} />);
    await user.click(screen.getByRole("button", { name: EXAMPLE_QUESTIONS[0] ?? "" }));
    expect(questionInput().value).toBe(EXAMPLE_QUESTIONS[0]);
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(calledUrls(fetchMock)).toEqual(["/api/ask"]);
    expect(JSON.parse(String(fetchMock.mock.calls[0]?.[1]?.body))).toEqual({
      question: EXAMPLE_QUESTIONS[0],
    });
    await waitFor(() => {
      expect(screen.queryByText(copy.loading)).not.toBeInTheDocument();
    });
  });

  it("sends the trimmed typed question", async () => {
    const fetchMock = mockFetch(() => Promise.resolve(jsonResponse(abstainedBody())));
    const user = userEvent.setup();
    render(<App api={apiWith(fetchMock)} />);
    await user.type(questionInput(), "  why?  {Enter}");
    expect(JSON.parse(String(fetchMock.mock.calls[0]?.[1]?.body))).toEqual({ question: "why?" });
    await waitFor(() => {
      expect(screen.queryByText(copy.loading)).not.toBeInTheDocument();
    });
  });

  it("shows Summoning... and disables the controls while pending, and ignores a second submit", async () => {
    const pending = deferred<Response>();
    const fetchMock = mockFetch(() => pending.promise);
    const user = userEvent.setup();
    const { container } = render(<App api={apiWith(fetchMock)} />);
    await user.type(questionInput(), "why?");
    await user.click(screen.getByRole("button", { name: copy.submit }));

    expect(screen.getAllByText(copy.loading).length).toBeGreaterThanOrEqual(1);
    expect(container.querySelector(".say")?.textContent).toBe(copy.loading);
    expect(questionInput()).toBeDisabled();
    const button = screen.getByRole("button", { name: copy.loading });
    expect(button).toBeDisabled();
    // Examples are not on the page during loading, so they cannot be activated.
    expect(screen.queryByRole("button", { name: EXAMPLE_QUESTIONS[0] ?? "" })).not.toBeInTheDocument();

    const form = container.querySelector("form");
    expect(form).not.toBeNull();
    if (form !== null) {
      fireEvent.submit(form);
    }
    expect(fetchMock).toHaveBeenCalledTimes(1);

    pending.resolve(jsonResponse(abstainedBody()));
    await waitFor(() => {
      expect(screen.queryByText(copy.loading)).not.toBeInTheDocument();
    });
  });

  it("shows exactly one Reconstruction_Label in the empty and loading views", async () => {
    const pending = deferred<Response>();
    const user = userEvent.setup();
    render(<App api={apiWith(mockFetch(() => pending.promise))} />);
    expect(labelCount()).toBe(1);
    await user.type(questionInput(), "why?{Enter}");
    expect(screen.getByRole("button", { name: copy.loading })).toBeDisabled();
    expect(labelCount()).toBe(1);
    pending.resolve(jsonResponse(abstainedBody()));
    await waitFor(() => {
      expect(screen.queryByText(copy.loading)).not.toBeInTheDocument();
    });
  });
});

describe("App answered view", () => {
  it("replaces Summoning... with the Answer_Card and one Reconstruction_Label", async () => {
    const fetchMock = mockFetch(() => Promise.resolve(jsonResponse(answeredBody())));
    const user = userEvent.setup();
    render(<App api={apiWith(fetchMock)} />);
    await user.type(questionInput(), "why redis?{Enter}");
    expect(await screen.findByRole("heading", { name: copy.answerHeading })).toBeInTheDocument();
    expect(screen.queryByText(copy.loading)).not.toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: /^Citation \d$/ })).toHaveLength(3);
    expect(labelCount()).toBe(1);
    expect(questionInput()).toBeEnabled();
  });
});

describe("App abstained view", () => {
  async function askUntilAbstained() {
    const body = { ...abstainedBody(), answer: "NOPE-ANSWER-TEXT" };
    const fetchMock = mockFetch(() => Promise.resolve(jsonResponse(body)));
    const user = userEvent.setup();
    render(<App api={apiWith(fetchMock)} />);
    await user.type(questionInput(), "what about kafka?{Enter}");
    await inResult().findByText(copy.abstained);
    return { user, fetchMock };
  }

  it("shows exactly the abstention text and two buttons, not the response answer", async () => {
    await askUntilAbstained();
    expect(inResult().getByText(copy.abstained)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: copy.abstainedExample })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: copy.abstainedAgain })).toBeInTheDocument();
    expect(screen.queryByText(/NOPE-ANSWER-TEXT/)).not.toBeInTheDocument();
    expect(labelCount()).toBe(1);
  });

  it("'Try an example' shows the four examples and focuses the first", async () => {
    const { user } = await askUntilAbstained();
    await user.click(screen.getByRole("button", { name: copy.abstainedExample }));
    const first = screen.getByRole("button", { name: EXAMPLE_QUESTIONS[0] ?? "" });
    for (const question of EXAMPLE_QUESTIONS) {
      expect(screen.getByRole("button", { name: question })).toBeInTheDocument();
    }
    expect(first).toHaveFocus();
    expect(inResult().queryByText(copy.abstained)).not.toBeInTheDocument();
    expect(labelCount()).toBe(1);
  });

  it("'Ask again' clears the result, focuses the input and keeps the draft", async () => {
    const { user } = await askUntilAbstained();
    await user.click(screen.getByRole("button", { name: copy.abstainedAgain }));
    expect(inResult().queryByText(copy.abstained)).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: EXAMPLE_QUESTIONS[0] ?? "" })).not.toBeInTheDocument();
    expect(questionInput()).toHaveFocus();
    expect(questionInput().value).toBe("what about kafka?");
    expect(labelCount()).toBe(1);
  });
});

describe("App error view", () => {
  const RAW = "SECRET-RAW-ERROR";
  const REQUEST_ID = "req-9f8e7d6c";

  function failing(status: number): () => Promise<Response> {
    return () =>
      Promise.resolve(new Response(RAW, { status, headers: { "x-request-id": REQUEST_ID } }));
  }

  const cases: [string, () => Promise<Response>][] = [
    ["a 500", failing(500)],
    ["a 404", failing(404)],
    ["a 422", failing(422)],
    ["a 503", failing(503)],
    ["a rejected fetch", () => Promise.reject(new TypeError(RAW))],
    ["invalid JSON", () => Promise.resolve(new Response(`${RAW} {`, { status: 200 }))],
    ["a wrong shape", () => Promise.resolve(jsonResponse({ status: "answered", note: RAW }))],
    [
      "answered with empty citations",
      () => Promise.resolve(jsonResponse({ ...answeredBody(), citations: [] })),
    ],
  ];

  it.each(cases)("shows the fixed message and Retry for %s, with no raw text", async (_name, fail) => {
    const fetchMock = mockFetch(fail);
    const user = userEvent.setup();
    const { container } = render(<App api={apiWith(fetchMock)} />);
    await user.type(questionInput(), "why?{Enter}");
    expect(await inResult().findByText(copy.error)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: copy.retry })).toBeInTheDocument();
    const text = container.textContent;
    expect(text).not.toContain(RAW);
    expect(text).not.toContain(REQUEST_ID);
    expect(text).not.toMatch(/\b(500|404|422|503)\b/);
    expect(labelCount()).toBe(1);
  });

  it("shows the fixed message after a 45 s timeout", async () => {
    vi.useFakeTimers();
    try {
      const fetchMock = mockFetch(() => new Promise<Response>(() => undefined));
      const { container } = render(<App api={apiWith(fetchMock)} />);
      fireEvent.change(questionInput(), { target: { value: "why?" } });
      const form = container.querySelector("form");
      if (form === null) {
        throw new Error("form missing");
      }
      fireEvent.submit(form);
      expect(screen.getAllByText(copy.loading).length).toBeGreaterThan(0);
      await act(async () => {
        await vi.advanceTimersByTimeAsync(45_000);
      });
      expect(inResult().getByText(copy.error)).toBeInTheDocument();
      expect(screen.getByRole("button", { name: copy.retry })).toBeInTheDocument();
    } finally {
      vi.useRealTimers();
    }
  });

  it("Retry resends the last submitted question even after the draft was edited", async () => {
    let calls = 0;
    const fetchMock = mockFetch(() => {
      calls += 1;
      return calls === 1 ? failing(503)() : Promise.resolve(jsonResponse(abstainedBody()));
    });
    const user = userEvent.setup();
    render(<App api={apiWith(fetchMock)} />);
    await user.type(questionInput(), "first question{Enter}");
    await inResult().findByText(copy.error);
    await user.type(questionInput(), " plus an edit");
    await user.click(screen.getByRole("button", { name: copy.retry }));
    await inResult().findByText(copy.abstained);
    expect(fetchMock).toHaveBeenCalledTimes(2);
    const bodies = fetchMock.mock.calls.map(([, init]) => JSON.parse(String(init?.body)) as unknown);
    expect(bodies).toEqual([{ question: "first question" }, { question: "first question" }]);
    expect(questionInput().value).toBe("first question plus an edit");
  });

  it("can fail, retry and fail again with the same fixed message", async () => {
    const fetchMock = mockFetch(failing(500));
    const user = userEvent.setup();
    render(<App api={apiWith(fetchMock)} />);
    await user.type(questionInput(), "why?{Enter}");
    await inResult().findByText(copy.error);
    await user.click(screen.getByRole("button", { name: copy.retry }));
    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledTimes(2);
    });
    expect(await inResult().findByText(copy.error)).toBeInTheDocument();
  });
});

describe("App live region", () => {
  it("has exactly one live region, empty at first", () => {
    const { container } = render(
      <App api={apiWith(mockFetch(() => Promise.resolve(jsonResponse(abstainedBody()))))} />,
    );
    expect(container.querySelectorAll("[aria-live]")).toHaveLength(1);
    expect(container.querySelectorAll("[role='alert'], [role='status']")).toHaveLength(1);
    expect(liveRegion()).toHaveAttribute("aria-live", "polite");
    expect(liveRegion()).toBeEmptyDOMElement();
  });

  it("announces the answered heading and answer text without moving focus", async () => {
    const response = answeredBody();
    const fetchMock = mockFetch(() => Promise.resolve(jsonResponse(response)));
    const user = userEvent.setup();
    const { container } = render(<App api={apiWith(fetchMock)} />);
    await user.type(questionInput(), "why?{Enter}");
    await screen.findByRole("heading", { name: copy.answerHeading });
    expect(liveRegion().textContent).toBe(`${copy.answerHeading} ${response.answer}`);
    expect(container.querySelectorAll("[aria-live]")).toHaveLength(1);
    expect(document.activeElement).not.toBe(liveRegion());
    expect(document.activeElement?.closest("[role='status']")).toBeNull();
  });

  it("announces the abstention text", async () => {
    const fetchMock = mockFetch(() => Promise.resolve(jsonResponse(abstainedBody())));
    const user = userEvent.setup();
    render(<App api={apiWith(fetchMock)} />);
    await user.type(questionInput(), "why?{Enter}");
    await inResult().findByText(copy.abstained);
    expect(liveRegion().textContent).toBe(copy.abstained);
  });

  it("announces the error text and nothing raw", async () => {
    const fetchMock = mockFetch(() => Promise.resolve(new Response("SECRET-RAW-ERROR", { status: 500 })));
    const user = userEvent.setup();
    render(<App api={apiWith(fetchMock)} />);
    await user.type(questionInput(), "why?{Enter}");
    await inResult().findByText(copy.error);
    expect(liveRegion().textContent).toBe(copy.error);
  });

  it("clears the announcement when a new question is submitted", async () => {
    const second = deferred<Response>();
    let calls = 0;
    const fetchMock = mockFetch(() => {
      calls += 1;
      return calls === 1 ? Promise.resolve(jsonResponse(abstainedBody())) : second.promise;
    });
    const user = userEvent.setup();
    render(<App api={apiWith(fetchMock)} />);
    await user.type(questionInput(), "first{Enter}");
    await inResult().findByText(copy.abstained);
    expect(liveRegion().textContent).toBe(copy.abstained);
    await user.click(screen.getByRole("button", { name: copy.abstainedAgain }));
    await user.type(questionInput(), " again{Enter}");
    expect(screen.getAllByText(copy.loading).length).toBeGreaterThan(0);
    expect(liveRegion()).toBeEmptyDOMElement();
    second.resolve(jsonResponse(abstainedBody()));
    await inResult().findByText(copy.abstained);
  });

  it("does not take focus from the input when the announcement is set", async () => {
    const fetchMock = mockFetch(() => Promise.resolve(jsonResponse(abstainedBody())));
    const user = userEvent.setup();
    render(<App api={apiWith(fetchMock)} />);
    await user.type(questionInput(), "why?{Enter}");
    await inResult().findByText(copy.abstained);
    // The input was disabled while pending, so focus was released to the body. The card does not
    // pull it anywhere else.
    expect(document.activeElement === document.body || document.activeElement === questionInput()).toBe(true);
  });
});

describe("App keyboard flow", () => {
  it("runs ask, marker, open source and Escape with the keyboard alone", async () => {
    const response = answeredBody();
    const fetchMock = mockFetch((url) =>
      Promise.resolve(
        url === "/api/ask"
          ? jsonResponse(response)
          : jsonResponse({ ...evidenceBody(), item_id: decodeURIComponent(url.split("/").pop() ?? "") }),
      ),
    );
    const user = userEvent.setup();
    render(<App api={apiWith(fetchMock)} />);

    // The Nav_Bar comes first: brand, Home, How it works, Case file (the Sound_Toggle is disabled in jsdom), then the input.
    for (let step = 0; step < 8 && document.activeElement !== questionInput(); step += 1) {
      await user.tab();
    }
    expect(questionInput()).toHaveFocus();
    await user.keyboard("why did redis go?{Enter}");
    await screen.findByRole("heading", { name: copy.answerHeading });

    // Tab to the first marker, then activate it with Enter.
    const marker = screen.getByRole("button", { name: "Citation 1" });
    for (let step = 0; step < 12 && document.activeElement !== marker; step += 1) {
      await user.tab();
    }
    expect(marker).toHaveFocus();
    await user.keyboard("{Enter}");
    const firstItem = document.getElementById("citation-1");
    expect(firstItem).toHaveFocus();

    // Tab from the list item reaches its Open source button. Enter opens the panel.
    await user.tab();
    const opener = screen.getByRole("button", { name: copy.openSource(1) });
    expect(opener).toHaveFocus();
    await user.keyboard("{Enter}");
    const heading = await screen.findByRole("heading", { name: copy.sourceHeading(1) });
    expect(heading).toHaveFocus();
    await screen.findByRole("heading", { name: "Remove the Redis balance cache" });

    // Escape closes the panel and focus returns to the opener.
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("region")).not.toBeInTheDocument();
    expect(opener).toHaveFocus();

    // Network discipline over the whole flow.
    const urls = calledUrls(fetchMock);
    expect(urls).toEqual(["/api/ask", `/api/evidence/${encodeURIComponent(response.citations[0]?.item_id ?? "")}`]);
    const withBody = fetchMock.mock.calls.filter(([, init]) => init?.body !== undefined);
    expect(withBody).toHaveLength(1);
    expect(String(withBody[0]?.[0])).toBe("/api/ask");
    expect(JSON.parse(String(withBody[0]?.[1]?.body))).toEqual({ question: "why did redis go?" });
    for (const url of urls) {
      expect(url).not.toContain("redis go");
      expect(url).not.toContain("why");
    }
  });

  it("gives every button and the input an accessible name in every view", async () => {
    const fetchMock = mockFetch(() => Promise.resolve(jsonResponse(answeredBody())));
    const user = userEvent.setup();
    render(<App api={apiWith(fetchMock)} />);
    for (const element of [...screen.getAllByRole("button"), questionInput()]) {
      expect(element).toHaveAccessibleName();
    }
    await user.type(questionInput(), "why?{Enter}");
    await screen.findByRole("heading", { name: copy.answerHeading });
    for (const element of [...screen.getAllByRole("button"), questionInput()]) {
      expect(element).toHaveAccessibleName();
    }
    expect(screen.getByRole("list", { name: copy.citationsLabel })).toBeInTheDocument();
  });
});

describe("App atmosphere layer and Whisper_Line", () => {
  it("renders one aria-hidden backdrop with no role and nothing focusable in it", () => {
    const { container } = render(
      <App api={apiWith(mockFetch(() => Promise.resolve(jsonResponse(abstainedBody()))))} />,
    );
    const layers = container.querySelectorAll(".backdrop");
    expect(layers).toHaveLength(1);
    expect(layers[0]).toHaveAttribute("aria-hidden", "true");
    expect(layers[0]).not.toHaveAttribute("role");
    expect(layers[0]?.querySelector("button, a, input, [tabindex]")).toBeNull();
  });

  function whisper(): string {
    return document.querySelector(".whisper")?.textContent ?? "";
  }

  it("shows the empty line first, and the loading line while pending", async () => {
    const pending = deferred<Response>();
    const user = userEvent.setup();
    render(<App api={apiWith(mockFetch(() => pending.promise))} />);
    expect(whisper()).toBe(copy.whispers.empty);
    expect(whisper()).toBe("The dead are patient, but your deadline isn't. Pick a question below.");
    await user.type(questionInput(), "why?{Enter}");
    expect(whisper()).toBe(copy.whispers.loading);
    pending.resolve(jsonResponse(abstainedBody()));
    await inResult().findByText(copy.abstained);
  });

  it("shows the answered, abstained, error and cleared lines", async () => {
    const queue: (() => Promise<Response>)[] = [
      () => Promise.resolve(jsonResponse(answeredBody())),
      () => Promise.resolve(jsonResponse(abstainedBody())),
      () => Promise.resolve(new Response("x", { status: 500 })),
    ];
    const fetchMock = mockFetch(() => (queue.shift() ?? (() => Promise.reject(new Error("none"))))());
    const user = userEvent.setup();
    render(<App api={apiWith(fetchMock)} />);

    await user.type(questionInput(), "one{Enter}");
    await screen.findByRole("heading", { name: copy.answerHeading });
    expect(whisper()).toBe(copy.whispers.answered);

    await user.type(questionInput(), " two{Enter}");
    await inResult().findByText(copy.abstained);
    expect(whisper()).toBe(copy.whispers.abstained);

    await user.click(screen.getByRole("button", { name: copy.abstainedAgain }));
    expect(whisper()).toBe(copy.whispers.cleared);

    await user.type(questionInput(), " three{Enter}");
    await inResult().findByText(copy.error);
    expect(whisper()).toBe(copy.whispers.error);
  });

  it("has one non-empty line per view, each pointing to a next action", () => {
    for (const line of Object.values(copy.whispers)) {
      expect(line.trim().length).toBeGreaterThan(10);
      expect(line.length).toBeLessThan(100);
    }
    expect(Object.keys(copy.whispers).sort()).toEqual(
      ["abstained", "answered", "cleared", "empty", "error", "loading"],
    );
  });
});

describe("App loading view", () => {
  it("shows the Ouija view and still finds Summoning... by text while pending", async () => {
    const pending = deferred<Response>();
    const user = userEvent.setup();
    const { container } = render(<App api={apiWith(mockFetch(() => pending.promise))} />);
    await user.type(questionInput(), "why?{Enter}");
    expect(container.querySelector(".stage svg.ouija")).toHaveAttribute("aria-hidden", "true");
    expect(inResult().getByText(copy.loading)).toBeVisible();
    expect(inResult().getByText(copy.loading).closest("[aria-hidden='true']")).toBeNull();
    expect(container.querySelector(".joke")?.textContent).toBe(copy.loadingLines[0]);
    expect(container.querySelectorAll(".riser")).toHaveLength(2);
    pending.resolve(jsonResponse(abstainedBody()));
    await inResult().findByText(copy.abstained);
    expect(container.querySelector(".stage")).toBeNull();
    expect(container.querySelector(".riser")).toBeNull();
  });
});

describe("App decorations are hidden from assistive technology", () => {
  it("keeps every SVG inside an aria-hidden element in the empty, answered, abstained and error views", async () => {
    const queue: (() => Promise<Response>)[] = [
      () => Promise.resolve(jsonResponse(answeredBody())),
      () => Promise.resolve(jsonResponse(abstainedBody())),
      () => Promise.resolve(new Response("x", { status: 500 })),
    ];
    const fetchMock = mockFetch(() => (queue.shift() ?? (() => Promise.reject(new Error("none"))))());
    const user = userEvent.setup();
    const { container } = render(<App api={apiWith(fetchMock)} />);

    function expectAllHidden(name: string): void {
      const svgs = container.querySelectorAll("svg");
      expect(svgs.length, `${name}: no SVG found`).toBeGreaterThan(0);
      for (const svg of svgs) {
        expect(svg.closest("[aria-hidden='true']"), `${name}: an SVG is exposed`).not.toBeNull();
      }
    }

    expectAllHidden("empty");
    expect(container.querySelector(".hero svg")).not.toBeNull();
    await user.type(questionInput(), "one{Enter}");
    await screen.findByRole("heading", { name: copy.answerHeading });
    expect(container.querySelector(".peek svg")).not.toBeNull();
    expectAllHidden("answered");
    await user.type(questionInput(), " two{Enter}");
    await inResult().findByText(copy.abstained);
    expect(container.querySelector(".abstained-card .reaction-art svg")).not.toBeNull();
    expectAllHidden("abstained");
    await user.click(screen.getByRole("button", { name: copy.abstainedAgain }));
    await user.type(questionInput(), " three{Enter}");
    await inResult().findByText(copy.error);
    expect(container.querySelector(".error-card .toppled svg")).not.toBeNull();
    expectAllHidden("error");
  });
});
