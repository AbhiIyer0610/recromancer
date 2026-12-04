import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { abstainedBody, answeredBody, evidenceBody, jsonResponse } from "../test/fixtures";
import { ApiFailure, REQUEST_TIMEOUT_MS, createApiClient } from "./client";

const RAW = "SECRET-RAW-ERROR";
const QUESTION = "Why did Priya remove the Redis balance cache?";

type FetchMock = ReturnType<typeof vi.fn<typeof fetch>>;

function mockFetch(impl: (url: string, init: RequestInit) => Promise<Response>): FetchMock {
  return vi.fn<typeof fetch>((input, init) => impl(String(input), init ?? {}));
}

/** A fetch that never answers and rejects with an AbortError when its signal aborts. */
function hangingFetch(): FetchMock {
  return mockFetch(
    (_url, init) =>
      new Promise<Response>((_resolve, reject) => {
        init.signal?.addEventListener("abort", () => {
          reject(new DOMException("aborted", "AbortError"));
        });
      }),
  );
}

async function failureOf(promise: Promise<unknown>): Promise<ApiFailure> {
  try {
    await promise;
  } catch (error) {
    expect(error).toBeInstanceOf(ApiFailure);
    return error as ApiFailure;
  }
  throw new Error("expected a rejection");
}

beforeEach(() => {
  vi.useFakeTimers();
});

afterEach(() => {
  vi.useRealTimers();
});

describe("askQuestion request", () => {
  it("calls fetch once with POST /api/ask and a body of exactly {question}", async () => {
    const fetchMock = mockFetch(() => Promise.resolve(jsonResponse(answeredBody())));
    const client = createApiClient({ fetch: fetchMock });
    const result = await client.askQuestion(QUESTION);
    expect(result.status).toBe("answered");
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [url, init] = fetchMock.mock.calls[0] ?? [];
    expect(url).toBe("/api/ask");
    expect(init?.method).toBe("POST");
    expect(new Headers(init?.headers).get("Content-Type")).toBe("application/json");
    expect(JSON.parse(String(init?.body))).toEqual({ question: QUESTION });
  });

  it("returns an abstained response", async () => {
    const client = createApiClient({
      fetch: mockFetch(() => Promise.resolve(jsonResponse(abstainedBody()))),
    });
    expect((await client.askQuestion(QUESTION)).status).toBe("abstained");
  });

  it("uses the global fetch, looked up at call time, when none is injected", async () => {
    const client = createApiClient();
    const stub = mockFetch(() => Promise.resolve(jsonResponse(abstainedBody())));
    vi.stubGlobal("fetch", stub);
    try {
      await client.askQuestion(QUESTION);
      expect(stub).toHaveBeenCalledTimes(1);
    } finally {
      vi.unstubAllGlobals();
    }
  });
});

describe("getEvidence request", () => {
  it("calls fetch with GET and the URL-encoded item id", async () => {
    const fetchMock = mockFetch(() => Promise.resolve(jsonResponse(evidenceBody())));
    const client = createApiClient({ fetch: fetchMock });
    const item = await client.getEvidence("pr-0142-remove-redis-cache");
    expect(item.title).toBe("Remove the Redis balance cache");
    const [url, init] = fetchMock.mock.calls[0] ?? [];
    expect(url).toBe("/api/evidence/pr-0142-remove-redis-cache");
    expect(init?.method).toBe("GET");
    expect(init?.body).toBeUndefined();
  });

  it.each(["a/b", "a?b=1", "a#b", "a%b", "a b", "../x"])("encodes the id %s", async (id) => {
    const fetchMock = mockFetch(() => Promise.resolve(jsonResponse({ ...evidenceBody(), item_id: id })));
    await createApiClient({ fetch: fetchMock }).getEvidence(id);
    expect(fetchMock.mock.calls[0]?.[0]).toBe("/api/evidence/" + encodeURIComponent(id));
  });

  it("rejects an item whose id differs from the requested one", async () => {
    const client = createApiClient({
      fetch: mockFetch(() => Promise.resolve(jsonResponse(evidenceBody()))),
    });
    expect((await failureOf(client.getEvidence("some-other-id"))).reason).toBe("shape");
  });
});

describe("failures", () => {
  it.each([400, 404, 422, 500, 503])("maps status %i to http without echoing the body", async (status) => {
    const client = createApiClient({
      fetch: mockFetch(() => Promise.resolve(new Response(RAW, { status }))),
    });
    for (const failure of [
      await failureOf(client.askQuestion(QUESTION)),
      await failureOf(client.getEvidence("some-item")),
    ]) {
      expect(failure.reason).toBe("http");
      expect(failure.message).not.toContain(RAW);
      expect(failure.message).not.toContain(String(status));
      expect(failure.message).not.toContain(QUESTION);
    }
  });

  it("does not read the body of a non-200 response", async () => {
    const json = vi.fn();
    const text = vi.fn();
    const response = { status: 500, ok: false, json, text } as unknown as Response;
    const client = createApiClient({ fetch: mockFetch(() => Promise.resolve(response)) });
    expect((await failureOf(client.askQuestion(QUESTION))).reason).toBe("http");
    expect(json).not.toHaveBeenCalled();
    expect(text).not.toHaveBeenCalled();
  });

  it("treats a 2xx other than 200 as http", async () => {
    const client = createApiClient({
      fetch: mockFetch(() => Promise.resolve(jsonResponse(answeredBody(), 201))),
    });
    expect((await failureOf(client.askQuestion(QUESTION))).reason).toBe("http");
  });

  it("maps a rejected fetch to network without echoing its message", async () => {
    const client = createApiClient({
      fetch: mockFetch(() => Promise.reject(new TypeError(`${RAW} ${QUESTION}`))),
    });
    const failure = await failureOf(client.askQuestion(QUESTION));
    expect(failure.reason).toBe("network");
    expect(failure.message).not.toContain(RAW);
    expect(failure.message).not.toContain(QUESTION);
    expect(failure.cause).toBeUndefined();
  });

  it("maps a fetch that throws synchronously to network", async () => {
    const client = createApiClient({
      fetch: vi.fn<typeof fetch>(() => {
        throw new TypeError(RAW);
      }),
    });
    expect((await failureOf(client.askQuestion(QUESTION))).reason).toBe("network");
  });

  it.each([
    ["invalid JSON", () => new Response("not json {", { status: 200 })],
    ["an empty body", () => new Response("", { status: 200 })],
    ["JSON null", () => jsonResponse(null)],
    ["a wrong shape", () => jsonResponse({ status: "answered" })],
    ["answered with no citations", () => jsonResponse({ ...answeredBody(), citations: [] })],
  ])("maps %s to shape", async (_name, make) => {
    const client = createApiClient({ fetch: mockFetch(() => Promise.resolve(make())) });
    expect((await failureOf(client.askQuestion(QUESTION))).reason).toBe("shape");
  });
});

describe("timeout and abort", () => {
  it("uses 45 seconds", () => {
    expect(REQUEST_TIMEOUT_MS).toBe(45_000);
  });

  it("times out at exactly 45 000 ms and not at 44 999", async () => {
    const client = createApiClient({ fetch: hangingFetch() });
    const outcome = client.askQuestion(QUESTION).then(
      () => "resolved" as const,
      (error: unknown) => error,
    );
    let settled = false;
    void outcome.then(() => {
      settled = true;
    });
    await vi.advanceTimersByTimeAsync(44_999);
    expect(settled).toBe(false);
    await vi.advanceTimersByTimeAsync(1);
    const failure = await outcome;
    expect(failure).toBeInstanceOf(ApiFailure);
    expect((failure as ApiFailure).reason).toBe("timeout");
  });

  it("times out even when the injected fetch ignores the signal", async () => {
    const client = createApiClient({
      fetch: mockFetch(() => new Promise<Response>(() => undefined)),
    });
    const outcome = client.getEvidence("some-item").then(
      () => "resolved" as const,
      (error: unknown) => error,
    );
    await vi.advanceTimersByTimeAsync(REQUEST_TIMEOUT_MS);
    expect(((await outcome) as ApiFailure).reason).toBe("timeout");
  });

  it("times out while the body is still being read", async () => {
    const response = { status: 200, json: () => new Promise(() => undefined) } as unknown as Response;
    const client = createApiClient({ fetch: mockFetch(() => Promise.resolve(response)) });
    const outcome = client.askQuestion(QUESTION).then(
      () => "resolved" as const,
      (error: unknown) => error,
    );
    await vi.advanceTimersByTimeAsync(REQUEST_TIMEOUT_MS);
    expect(((await outcome) as ApiFailure).reason).toBe("timeout");
  });

  it("honors a custom timeoutMs", async () => {
    const client = createApiClient({ fetch: hangingFetch(), timeoutMs: 1_000 });
    const outcome = client.askQuestion(QUESTION).then(
      () => "resolved" as const,
      (error: unknown) => error,
    );
    await vi.advanceTimersByTimeAsync(1_000);
    expect(((await outcome) as ApiFailure).reason).toBe("timeout");
  });

  it("maps a caller abort to aborted", async () => {
    const controller = new AbortController();
    const client = createApiClient({ fetch: hangingFetch() });
    const outcome = client.getEvidence("some-item", controller.signal).then(
      () => "resolved" as const,
      (error: unknown) => error,
    );
    controller.abort();
    expect(((await outcome) as ApiFailure).reason).toBe("aborted");
  });

  it("rejects with aborted without calling fetch when the signal is already aborted", async () => {
    const controller = new AbortController();
    controller.abort();
    const fetchMock = hangingFetch();
    const client = createApiClient({ fetch: fetchMock });
    expect((await failureOf(client.askQuestion(QUESTION, controller.signal))).reason).toBe("aborted");
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("clears its timer after success, failure and abort", async () => {
    const ok = createApiClient({ fetch: mockFetch(() => Promise.resolve(jsonResponse(answeredBody()))) });
    await ok.askQuestion(QUESTION);
    expect(vi.getTimerCount()).toBe(0);

    const bad = createApiClient({ fetch: mockFetch(() => Promise.resolve(new Response("", { status: 500 }))) });
    await failureOf(bad.askQuestion(QUESTION));
    expect(vi.getTimerCount()).toBe(0);

    const controller = new AbortController();
    const hang = createApiClient({ fetch: hangingFetch() });
    const outcome = failureOf(hang.askQuestion(QUESTION, controller.signal));
    controller.abort();
    await outcome;
    expect(vi.getTimerCount()).toBe(0);
  });
});
