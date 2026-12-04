// The JSON contract of the two endpoints the page uses. Mirrors the backend response bodies.
// This module imports nothing.

export type AskStatus = "answered" | "abstained";

export interface Citation {
  chunk_id: string;
  item_id: string;
  quote: string;
  kind: string;
  author: string;
  /** UTC, YYYY-MM-DDTHH:MM:SSZ */
  timestamp: string;
  /** Exactly one of url and path is present. */
  url?: string;
  path?: string;
}

export interface AskResponse {
  status: AskStatus;
  answer: string;
  citations: Citation[];
}

export interface EvidenceChunk {
  chunk_id: string;
  position: number;
  start_offset: number;
  end_offset: number;
  text: string;
}

export interface EvidenceItem {
  item_id: string;
  kind: string;
  author: string;
  /** UTC, YYYY-MM-DDTHH:MM:SSZ */
  timestamp: string;
  title: string;
  body: string;
  /** Exactly one of url and path is present. */
  url?: string;
  path?: string;
  references: string[];
  chunks: EvidenceChunk[];
}

export type ApiFailureReason = "http" | "network" | "timeout" | "shape" | "aborted";

const FAILURE_MESSAGES: Record<ApiFailureReason, string> = {
  http: "The service answered with an error status.",
  network: "The service could not be reached.",
  timeout: "The service did not answer in time.",
  shape: "The service answered with an unexpected body.",
  aborted: "The request was replaced by a newer one.",
};

/**
 * Every failure of the API boundary. The message is fixed per reason. It never holds response
 * text, URLs, status codes or the question, so it is safe to log and cannot leak into the page.
 */
export class ApiFailure extends Error {
  readonly reason: ApiFailureReason;

  constructor(reason: ApiFailureReason) {
    super(FAILURE_MESSAGES[reason]);
    this.name = "ApiFailure";
    this.reason = reason;
  }
}
