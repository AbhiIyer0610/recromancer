import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { EvidenceItem } from "../api/types";
import { copy } from "../copy";
import { answeredBody, evidenceBody, jsonResponse } from "../test/fixtures";
import { apiWith, calledUrls, deferred, mockFetch, type FetchMock } from "../test/helpers";
import { AnswerCard } from "./AnswerCard";

const RAW = "SECRET-RAW-ERROR";
const ITEM_1 = "pr-0142-remove-redis-cache";
const ITEM_2 = "doc-architecture-overview";

function item(overrides: Partial<EvidenceItem> = {}): EvidenceItem {
  return { ...evidenceBody(), ...overrides };
}

function itemForPath(): EvidenceItem {
  const base = evidenceBody();
  delete base.url;
  return {
    ...base,
    item_id: ITEM_2,
    kind: "doc",
    title: "Architecture overview",
    path: "docs/architecture-overview.md",
    body: "Intro line.\nBalances are now computed from Postgres on every read.\nOutro line.",
  };
}

function renderCard(fetchMock: FetchMock, timeoutMs?: number) {
  const api = apiWith(fetchMock, timeoutMs);
  return render(
    <AnswerCard
      response={answeredBody()}
      loadEvidence={(itemId, signal) => api.getEvidence(itemId, signal)}
    />,
  );
}

function openButton(n: number): HTMLElement {
  return screen.getByRole("button", { name: copy.openSource(n) });
}

function panel(): HTMLElement {
  return screen.getByRole("region", { name: /^Source for citation/ });
}

afterEach(() => {
  vi.useRealTimers();
});

describe("SourcePanel: opening and loading", () => {
  it("requests the encoded evidence URL, shows a loading state and focuses the heading", async () => {
    const pending = deferred<Response>();
    const fetchMock = mockFetch(() => pending.promise);
    const user = userEvent.setup();
    renderCard(fetchMock);
    expect(screen.queryByRole("region")).not.toBeInTheDocument();
    await user.click(openButton(1));
    expect(calledUrls(fetchMock)).toEqual([`/api/evidence/${encodeURIComponent(ITEM_1)}`]);
    expect(fetchMock.mock.calls[0]?.[1]?.method).toBe("GET");
    expect(panel()).toBeInTheDocument();
    expect(screen.getByText(copy.sourceLoading)).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: copy.sourceHeading(1) })).toHaveFocus();
    pending.resolve(jsonResponse(item()));
    expect(await screen.findByRole("heading", { name: "Remove the Redis balance cache" })).toBeInTheDocument();
    expect(screen.queryByText(copy.sourceLoading)).not.toBeInTheDocument();
  });
});

describe("SourcePanel: loaded view", () => {
  it("shows title, author, date, body and the url as text inside a code element, with no link", async () => {
    const fetchMock = mockFetch(() => Promise.resolve(jsonResponse(item())));
    const user = userEvent.setup();
    renderCard(fetchMock);
    await user.click(openButton(1));
    await screen.findByRole("heading", { name: "Remove the Redis balance cache" });
    const view = within(panel());
    expect(view.getByText("priya-raman")).toBeInTheDocument();
    expect(view.getByText("2025-11-12")).toBeInTheDocument();
    expect(view.getByText("pull_request")).toBeInTheDocument();
    const code = panel().querySelector("code");
    expect(code?.textContent).toBe("https://example.invalid/ledgerline/pull/142");
    expect(panel().querySelector("a")).toBeNull();
    expect(panel().querySelector("pre")?.textContent).toBe(evidenceBody().body);
  });

  it("shows a path as plain text too", async () => {
    const fetchMock = mockFetch(() => Promise.resolve(jsonResponse(itemForPath())));
    const user = userEvent.setup();
    renderCard(fetchMock);
    await user.click(openButton(2));
    await screen.findByRole("heading", { name: "Architecture overview" });
    expect(panel().querySelector("code")?.textContent).toBe("docs/architecture-overview.md");
    expect(panel().querySelector("a")).toBeNull();
  });

  it("highlights the quote: the mark text equals the original body span", async () => {
    const fetchMock = mockFetch(() => Promise.resolve(jsonResponse(item())));
    const user = userEvent.setup();
    renderCard(fetchMock);
    await user.click(openButton(1));
    await screen.findByRole("heading", { name: "Remove the Redis balance cache" });
    const marks = panel().querySelectorAll("mark");
    expect(marks).toHaveLength(1);
    expect(marks[0]?.textContent).toBe(answeredBody().citations[0]?.quote);
    const pre = panel().querySelector("pre");
    expect(pre?.textContent).toBe(evidenceBody().body);
    const nodes = Array.from(pre?.childNodes ?? []).filter((node) => node.textContent !== "");
    expect(nodes.map((node) => node.nodeType)).toEqual([Node.TEXT_NODE, Node.ELEMENT_NODE, Node.TEXT_NODE]);
    expect(nodes[0]?.textContent).toBe("## Why\n\n");
    expect(nodes[2]?.textContent).toBe("\nBalances are now computed from Postgres on every read.");
    expect(within(panel()).queryByText(copy.sourceQuoteNotFound)).not.toBeInTheDocument();
  });

  it("highlights a quote that spans a line break in the body", async () => {
    const wrapped = item({
      body: "## Why\n\nCache invalidation raced\nwith the nightly  settlement import.\nMore text.",
    });
    const fetchMock = mockFetch(() => Promise.resolve(jsonResponse(wrapped)));
    const user = userEvent.setup();
    renderCard(fetchMock);
    await user.click(openButton(1));
    await screen.findByRole("heading", { name: "Remove the Redis balance cache" });
    expect(panel().querySelector("mark")?.textContent).toBe(
      "Cache invalidation raced\nwith the nightly  settlement import.",
    );
    expect(panel().querySelector("pre")?.textContent).toBe(wrapped.body);
  });

  it("shows no mark and shows the quote above the body when the quote is not in the body", async () => {
    const other = item({ body: "A different body that never says it." });
    const fetchMock = mockFetch(() => Promise.resolve(jsonResponse(other)));
    const user = userEvent.setup();
    renderCard(fetchMock);
    await user.click(openButton(1));
    await screen.findByRole("heading", { name: "Remove the Redis balance cache" });
    expect(panel().querySelector("mark")).toBeNull();
    const quote = panel().querySelector("blockquote");
    expect(quote?.textContent).toBe(answeredBody().citations[0]?.quote);
    const pre = panel().querySelector("pre");
    expect(pre?.textContent).toBe(other.body);
    expect(quote !== null && pre !== null && (quote.compareDocumentPosition(pre) & Node.DOCUMENT_POSITION_FOLLOWING) !== 0).toBe(true);
    expect(within(panel()).getByText(copy.sourceQuoteNotFound)).toBeInTheDocument();
  });

  it("renders HTML in the title and body as visible text, never as elements", async () => {
    const payload = "<img src=x onerror=alert(1)>";
    const hostile = item({ title: payload, body: `${payload}\nCache invalidation raced with the nightly settlement import.` });
    const fetchMock = mockFetch(() => Promise.resolve(jsonResponse(hostile)));
    const user = userEvent.setup();
    const { container } = renderCard(fetchMock);
    await user.click(openButton(1));
    await screen.findByRole("heading", { name: payload });
    expect(container.querySelector("img")).toBeNull();
    expect(container.querySelector("[onerror]")).toBeNull();
    expect(panel().querySelector("pre")?.textContent).toContain(payload);
  });
});

describe("SourcePanel: failures", () => {
  const cases: [string, () => Promise<Response>][] = [
    ["a 500 response", () => Promise.resolve(new Response(RAW, { status: 500 }))],
    ["a 404 response", () => Promise.resolve(new Response(RAW, { status: 404 }))],
    ["a 503 response", () => Promise.resolve(new Response(RAW, { status: 503 }))],
    ["a rejected fetch", () => Promise.reject(new TypeError(RAW))],
    ["invalid JSON", () => Promise.resolve(new Response(`${RAW} {`, { status: 200 }))],
    ["a wrong shape", () => Promise.resolve(jsonResponse({ title: RAW }))],
    ["an item with another id", () => Promise.resolve(jsonResponse(item({ item_id: "someone-else" })))],
  ];

  it.each(cases)("shows the fixed message and Retry for %s, and repeats the request on Retry", async (_name, fail) => {
    let calls = 0;
    const fetchMock = mockFetch(() => {
      calls += 1;
      return calls === 1 ? fail() : Promise.resolve(jsonResponse(item()));
    });
    const user = userEvent.setup();
    const { container } = renderCard(fetchMock);
    await user.click(openButton(1));
    expect(await screen.findByText("The spirits could not fetch that record. Try again?")).toBeInTheDocument();
    expect(container.textContent).not.toContain(RAW);
    expect(container.textContent).not.toMatch(/\b(404|500|503)\b/);
    await user.click(screen.getByRole("button", { name: copy.retry }));
    expect(await screen.findByRole("heading", { name: "Remove the Redis balance cache" })).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(calledUrls(fetchMock)[1]).toBe(calledUrls(fetchMock)[0]);
  });

  it("shows the fixed message after a 45 s timeout", async () => {
    vi.useFakeTimers();
    const fetchMock = mockFetch(() => new Promise<Response>(() => undefined));
    renderCard(fetchMock);
    fireEvent.click(openButton(1));
    expect(screen.getByText(copy.sourceLoading)).toBeInTheDocument();
    await act(async () => {
      await vi.advanceTimersByTimeAsync(45_000);
    });
    expect(screen.getByText(copy.sourceFailed)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: copy.retry })).toBeInTheDocument();
  });
});

describe("SourcePanel: closing and focus", () => {
  it("closes with the Close button and returns focus to the opener", async () => {
    const fetchMock = mockFetch(() => Promise.resolve(jsonResponse(item())));
    const user = userEvent.setup();
    renderCard(fetchMock);
    const opener = openButton(1);
    await user.click(opener);
    await screen.findByRole("heading", { name: "Remove the Redis balance cache" });
    await user.click(within(panel()).getByRole("button", { name: copy.close }));
    expect(screen.queryByRole("region")).not.toBeInTheDocument();
    expect(opener).toHaveFocus();
  });

  it("closes with Escape and returns focus to the opener", async () => {
    const fetchMock = mockFetch(() => Promise.resolve(jsonResponse(item())));
    const user = userEvent.setup();
    renderCard(fetchMock);
    const opener = openButton(1);
    await user.click(opener);
    await screen.findByRole("heading", { name: "Remove the Redis balance cache" });
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("region")).not.toBeInTheDocument();
    expect(opener).toHaveFocus();
  });

  it("does nothing on Escape when no panel is open", async () => {
    const fetchMock = mockFetch(() => Promise.resolve(jsonResponse(item())));
    const user = userEvent.setup();
    renderCard(fetchMock);
    await user.keyboard("{Escape}");
    expect(fetchMock).not.toHaveBeenCalled();
    expect(screen.queryByRole("region")).not.toBeInTheDocument();
  });

  it("closing while loading aborts the request and ignores a late response", async () => {
    const pending = deferred<Response>();
    const fetchMock = mockFetch(() => pending.promise);
    const user = userEvent.setup();
    renderCard(fetchMock);
    await user.click(openButton(1));
    await user.click(within(panel()).getByRole("button", { name: copy.close }));
    pending.resolve(jsonResponse(item()));
    await act(async () => {
      await Promise.resolve();
    });
    expect(screen.queryByRole("region")).not.toBeInTheDocument();
  });
});

describe("SourcePanel: replacing a request", () => {
  it("aborts the first request when a second citation is opened and ignores the late first response", async () => {
    const first = deferred<Response>();
    const second = deferred<Response>();
    const fetchMock = mockFetch((url) => (url.endsWith(ITEM_1) ? first.promise : second.promise));
    const user = userEvent.setup();
    renderCard(fetchMock);
    await user.click(openButton(1));
    await user.click(openButton(2));
    expect(calledUrls(fetchMock)).toEqual([`/api/evidence/${ITEM_1}`, `/api/evidence/${ITEM_2}`]);
    expect(screen.getByRole("heading", { name: copy.sourceHeading(2) })).toBeInTheDocument();

    second.resolve(jsonResponse(itemForPath()));
    expect(await screen.findByRole("heading", { name: "Architecture overview" })).toBeInTheDocument();

    first.resolve(jsonResponse(item()));
    await act(async () => {
      await Promise.resolve();
    });
    await waitFor(() => {
      expect(screen.queryByRole("heading", { name: "Remove the Redis balance cache" })).not.toBeInTheDocument();
    });
    expect(screen.getByRole("heading", { name: "Architecture overview" })).toBeInTheDocument();
  });
});
