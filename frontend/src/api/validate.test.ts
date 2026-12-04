import { describe, expect, it } from "vitest";
import { abstainedBody, answeredBody, evidenceBody } from "../test/fixtures";
import { ApiFailure } from "./types";
import { parseAskResponse, parseEvidenceItem } from "./validate";

type Loose = Record<string, unknown>;

function shapeFailure(run: () => unknown): void {
  try {
    run();
  } catch (error) {
    expect(error).toBeInstanceOf(ApiFailure);
    expect((error as ApiFailure).reason).toBe("shape");
    return;
  }
  throw new Error("expected an ApiFailure");
}

function answeredWith(patch: Loose): Loose {
  return { ...answeredBody(), ...patch };
}

function citationWith(patch: Loose): Loose {
  const body = answeredBody();
  return { ...body, citations: [{ ...body.citations[0], ...patch }] };
}

function without(source: object, key: string): Loose {
  const copy: Loose = { ...source };
  delete copy[key];
  return copy;
}

describe("parseAskResponse", () => {
  it("accepts valid answered and abstained bodies", () => {
    expect(parseAskResponse(answeredBody()).citations).toHaveLength(3);
    expect(parseAskResponse(abstainedBody()).status).toBe("abstained");
  });

  it("accepts unknown extra keys and drops them", () => {
    const parsed = parseAskResponse({ ...answeredBody(), extra: 1 });
    expect(parsed).not.toHaveProperty("extra");
  });

  it.each([
    ["a string", "text"],
    ["null", null],
    ["an array", []],
    ["a number", 7],
  ])("rejects %s", (_name, value) => {
    shapeFailure(() => parseAskResponse(value));
  });

  it.each([
    ["missing status", without(answeredBody(), "status")],
    ["unknown status", answeredWith({ status: "maybe" })],
    ["numeric status", answeredWith({ status: 1 })],
    ["missing answer", without(answeredBody(), "answer")],
    ["non-string answer", answeredWith({ answer: 5 })],
    ["missing citations", without(answeredBody(), "citations")],
    ["non-array citations", answeredWith({ citations: {} })],
    ["answered with empty citations", answeredWith({ citations: [] })],
    ["answered with empty answer", answeredWith({ answer: "" })],
    ["abstained with non-array citations", { ...abstainedBody(), citations: null }],
    ["citation that is not an object", answeredWith({ citations: ["x"] })],
    ["citation with empty quote", citationWith({ quote: "" })],
    ["citation with empty chunk_id", citationWith({ chunk_id: "" })],
    ["citation with empty item_id", citationWith({ item_id: "" })],
    ["citation with empty kind", citationWith({ kind: "" })],
    ["citation with empty author", citationWith({ author: "" })],
    ["citation with non-string author", citationWith({ author: 3 })],
    ["timestamp without Z", citationWith({ timestamp: "2025-11-12T14:05:26" })],
    ["date-only timestamp", citationWith({ timestamp: "2025-11-12" })],
    ["timestamp with extra characters", citationWith({ timestamp: "2025-11-12T14:05:26Zx" })],
    ["timestamp with fraction", citationWith({ timestamp: "2025-11-12T14:05:26.123Z" })],
    ["citation with both url and path", citationWith({ path: "a/b.md" })],
    ["citation with neither url nor path", citationWith({ url: undefined })],
    ["citation with url null", citationWith({ url: null })],
    ["citation with non-string url", citationWith({ url: 5 })],
    ["citation with empty url", citationWith({ url: "" })],
  ])("rejects %s", (_name, value) => {
    shapeFailure(() => parseAskResponse(value));
  });

  it("accepts a citation that uses path instead of url", () => {
    const body = answeredBody();
    const parsed = parseAskResponse(body);
    expect(parsed.citations[1]?.path).toBe("docs/architecture-overview.md");
    expect(parsed.citations[1]).not.toHaveProperty("url");
  });
});

describe("parseEvidenceItem", () => {
  const id = "pr-0142-remove-redis-cache";

  it("accepts a valid item", () => {
    const parsed = parseEvidenceItem(evidenceBody(), id);
    expect(parsed.title).toBe("Remove the Redis balance cache");
    expect(parsed.chunks).toHaveLength(1);
  });

  it("accepts an item with a path and an empty chunk list", () => {
    const item = { ...without(evidenceBody(), "url"), path: "docs/a.md", chunks: [] };
    expect(parseEvidenceItem(item, id).path).toBe("docs/a.md");
  });

  it("accepts unknown extra keys", () => {
    expect(() => parseEvidenceItem({ ...evidenceBody(), extra: true }, id)).not.toThrow();
  });

  it.each([
    ["null", null],
    ["an array", []],
    ["a string", "x"],
  ])("rejects %s", (_name, value) => {
    shapeFailure(() => parseEvidenceItem(value, id));
  });

  it.each([
    ["different item_id from the requested id", { ...evidenceBody(), item_id: "other-item" }],
    ["missing item_id", without(evidenceBody(), "item_id")],
    ["empty author", { ...evidenceBody(), author: "" }],
    ["bad timestamp", { ...evidenceBody(), timestamp: "yesterday" }],
    ["missing title", without(evidenceBody(), "title")],
    ["non-string body", { ...evidenceBody(), body: 4 }],
    ["both url and path", { ...evidenceBody(), path: "docs/a.md" }],
    ["neither url nor path", without(evidenceBody(), "url")],
    ["url null", { ...evidenceBody(), url: null }],
    ["non-array references", { ...evidenceBody(), references: "a" }],
    ["non-string reference", { ...evidenceBody(), references: [1] }],
    ["non-array chunks", { ...evidenceBody(), chunks: null }],
    ["chunk that is not an object", { ...evidenceBody(), chunks: [1] }],
    [
      "chunk with non-integer position",
      { ...evidenceBody(), chunks: [{ ...evidenceBody().chunks[0], position: 1.5 }] },
    ],
    [
      "chunk with string offset",
      { ...evidenceBody(), chunks: [{ ...evidenceBody().chunks[0], start_offset: "0" }] },
    ],
    [
      "chunk with empty chunk_id",
      { ...evidenceBody(), chunks: [{ ...evidenceBody().chunks[0], chunk_id: "" }] },
    ],
    [
      "chunk with missing text",
      { ...evidenceBody(), chunks: [without(evidenceBody().chunks[0] ?? {}, "text")] },
    ],
  ])("rejects %s", (_name, value) => {
    shapeFailure(() => parseEvidenceItem(value, id));
  });
});
