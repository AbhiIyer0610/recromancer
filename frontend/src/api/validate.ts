import {
  ApiFailure,
  type AskResponse,
  type Citation,
  type EvidenceChunk,
  type EvidenceItem,
} from "./types";

const TIMESTAMP_PATTERN = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/;

function mismatch(): never {
  throw new ApiFailure("shape");
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function str(value: unknown): string {
  return typeof value === "string" ? value : mismatch();
}

function nonEmptyStr(value: unknown): string {
  return typeof value === "string" && value.length > 0 ? value : mismatch();
}

function timestamp(value: unknown): string {
  return typeof value === "string" && TIMESTAMP_PATTERN.test(value) ? value : mismatch();
}

function integer(value: unknown): number {
  return typeof value === "number" && Number.isInteger(value) ? value : mismatch();
}

function array(value: unknown): unknown[] {
  return Array.isArray(value) ? value : mismatch();
}

function record(value: unknown): Record<string, unknown> {
  return isRecord(value) ? value : mismatch();
}

/** Exactly one of url and path must be a non-empty string. null and other types are rejected. */
function location(source: Record<string, unknown>): { url?: string; path?: string } {
  const hasUrl = source.url !== undefined;
  const hasPath = source.path !== undefined;
  if (hasUrl === hasPath) {
    return mismatch();
  }
  return hasUrl ? { url: nonEmptyStr(source.url) } : { path: nonEmptyStr(source.path) };
}

function parseCitation(value: unknown): Citation {
  const source = record(value);
  return {
    chunk_id: nonEmptyStr(source.chunk_id),
    item_id: nonEmptyStr(source.item_id),
    quote: nonEmptyStr(source.quote),
    kind: nonEmptyStr(source.kind),
    author: nonEmptyStr(source.author),
    timestamp: timestamp(source.timestamp),
    ...location(source),
  };
}

function parseChunk(value: unknown): EvidenceChunk {
  const source = record(value);
  return {
    chunk_id: nonEmptyStr(source.chunk_id),
    position: integer(source.position),
    start_offset: integer(source.start_offset),
    end_offset: integer(source.end_offset),
    text: str(source.text),
  };
}

/** Validate a POST /api/ask body. Throws ApiFailure("shape") on the first problem. */
export function parseAskResponse(value: unknown): AskResponse {
  const source = record(value);
  const status = source.status;
  if (status !== "answered" && status !== "abstained") {
    return mismatch();
  }
  const answer = str(source.answer);
  const citations = array(source.citations).map(parseCitation);
  if (status === "answered" && (answer.length === 0 || citations.length === 0)) {
    return mismatch();
  }
  return { status, answer, citations };
}

/** Validate a GET /api/evidence/{id} body. The item must be the one that was requested. */
export function parseEvidenceItem(value: unknown, expectedId: string): EvidenceItem {
  const source = record(value);
  const itemId = nonEmptyStr(source.item_id);
  if (itemId !== expectedId) {
    return mismatch();
  }
  return {
    item_id: itemId,
    kind: nonEmptyStr(source.kind),
    author: nonEmptyStr(source.author),
    timestamp: timestamp(source.timestamp),
    title: str(source.title),
    body: str(source.body),
    ...location(source),
    references: array(source.references).map(str),
    chunks: array(source.chunks).map(parseChunk),
  };
}
