import type { AskResponse, EvidenceItem } from "../api/types";

/** Fresh copies every call, so a test can mutate its own without affecting another. */

export function answeredBody(): AskResponse {
  return {
    status: "answered",
    answer:
      "The cache raced with the nightly import [1]. Balances now come from Postgres [2]. " +
      "The cleanup removed the settings [3].",
    citations: [
      {
        chunk_id: "pr-0142-remove-redis-cache:0",
        item_id: "pr-0142-remove-redis-cache",
        quote: "Cache invalidation raced with the nightly settlement import.",
        kind: "pull_request",
        author: "priya-raman",
        timestamp: "2025-11-12T14:05:26Z",
        url: "https://example.invalid/ledgerline/pull/142",
      },
      {
        chunk_id: "doc-architecture-overview:1",
        item_id: "doc-architecture-overview",
        quote: "Balances are now computed from Postgres on every read.",
        kind: "doc",
        author: "priya-raman",
        timestamp: "2025-12-01T09:00:00Z",
        path: "docs/architecture-overview.md",
      },
      {
        chunk_id: "commit-c40b8e2-drop-cache-settings:0",
        item_id: "commit-c40b8e2-drop-cache-settings",
        quote: "Nothing in the code reads these settings any more.",
        kind: "commit",
        author: "priya-raman",
        timestamp: "2025-11-13T10:30:00Z",
        url: "https://example.invalid/ledgerline/commit/c40b8e2",
      },
    ],
  };
}

export function abstainedBody(): AskResponse {
  return { status: "abstained", answer: "No evidence.", citations: [] };
}

export function evidenceBody(): EvidenceItem {
  return {
    item_id: "pr-0142-remove-redis-cache",
    kind: "pull_request",
    author: "priya-raman",
    timestamp: "2025-11-12T14:05:26Z",
    title: "Remove the Redis balance cache",
    body:
      "## Why\n\nCache invalidation raced with the nightly settlement import.\n" +
      "Balances are now computed from Postgres on every read.",
    url: "https://example.invalid/ledgerline/pull/142",
    references: ["issue-0211-stale-balances-after-import"],
    chunks: [
      {
        chunk_id: "pr-0142-remove-redis-cache:0",
        position: 0,
        start_offset: 0,
        end_offset: 60,
        text: "## Why\n\nCache invalidation raced with the nightly settlement import.",
      },
    ],
  };
}

/** A real Response with a JSON body and the given status. */
export function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}
