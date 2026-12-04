import { ApiFailure, type AskResponse, type EvidenceItem } from "./types";
import { parseAskResponse, parseEvidenceItem } from "./validate";

export { ApiFailure } from "./types";

/** Both endpoints give up after this long. A timeout is an ApiFailure("timeout"). */
export const REQUEST_TIMEOUT_MS = 45_000;

export interface ApiClient {
  askQuestion(question: string, signal?: AbortSignal): Promise<AskResponse>;
  getEvidence(itemId: string, signal?: AbortSignal): Promise<EvidenceItem>;
}

export interface ApiClientOptions {
  /** Injected for tests. Defaults to the global fetch, looked up at call time. */
  fetch?: typeof fetch;
  timeoutMs?: number;
}

export function createApiClient(options: ApiClientOptions = {}): ApiClient {
  const timeoutMs = options.timeoutMs ?? REQUEST_TIMEOUT_MS;
  const doFetch: typeof fetch =
    options.fetch ?? ((input, init) => globalThis.fetch(input, init));

  async function request<T>(
    url: string,
    init: RequestInit,
    parse: (body: unknown) => T,
    callerSignal: AbortSignal | undefined,
  ): Promise<T> {
    if (callerSignal?.aborted === true) {
      throw new ApiFailure("aborted");
    }
    const controller = new AbortController();
    let timedOut = false;
    const onCallerAbort = (): void => {
      controller.abort();
    };
    callerSignal?.addEventListener("abort", onCallerAbort, { once: true });
    const timer = setTimeout(() => {
      timedOut = true;
      controller.abort();
    }, timeoutMs);

    // Settles with a rejection when the request is aborted, even if the injected fetch ignores
    // the signal. The no-op catch keeps an unused rejection from being reported as unhandled.
    const aborted = new Promise<never>((_resolve, reject) => {
      controller.signal.addEventListener("abort", () => {
        reject(new ApiFailure(timedOut ? "timeout" : "aborted"));
      });
    });
    aborted.catch(() => undefined);

    const classify = (error: unknown, fallback: "network" | "shape"): ApiFailure => {
      if (error instanceof ApiFailure) {
        return error;
      }
      if (timedOut) {
        return new ApiFailure("timeout");
      }
      if (callerSignal?.aborted === true) {
        return new ApiFailure("aborted");
      }
      return new ApiFailure(fallback);
    };

    try {
      let response: Response;
      try {
        response = await Promise.race([doFetch(url, { ...init, signal: controller.signal }), aborted]);
      } catch (error) {
        throw classify(error, "network");
      }
      if (response.status !== 200) {
        // The body of an error response is never read.
        throw new ApiFailure("http");
      }
      let body: unknown;
      try {
        body = await Promise.race([response.json() as Promise<unknown>, aborted]);
      } catch (error) {
        throw classify(error, "shape");
      }
      return parse(body);
    } finally {
      clearTimeout(timer);
      callerSignal?.removeEventListener("abort", onCallerAbort);
    }
  }

  return {
    askQuestion(question, signal) {
      return request(
        "/api/ask",
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ question }),
        },
        parseAskResponse,
        signal,
      );
    },
    getEvidence(itemId, signal) {
      return request(
        "/api/evidence/" + encodeURIComponent(itemId),
        { method: "GET" },
        (body) => parseEvidenceItem(body, itemId),
        signal,
      );
    },
  };
}
