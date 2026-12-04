export type Segment =
  | { type: "text"; text: string }
  | { type: "marker"; n: number; raw: string };

const MARKER_PATTERN = /\[(\d+)\]/g;
const VALID_DIGITS = /^[1-9]\d{0,2}$/;

/**
 * Split an answer into text and citation markers. A `[n]` is a marker only when n is written
 * without leading zeros, has at most three digits and is at most citationCount. Every other
 * match stays inside a text segment. Joining the `text` or `raw` of all segments in order
 * gives back the input exactly.
 */
export function splitMarkers(answer: string, citationCount: number): Segment[] {
  const segments: Segment[] = [];
  let consumed = 0;
  for (const match of answer.matchAll(MARKER_PATTERN)) {
    const digits = match[1] ?? "";
    if (!VALID_DIGITS.test(digits)) {
      continue;
    }
    const n = Number(digits);
    if (n > citationCount) {
      continue;
    }
    if (match.index > consumed) {
      segments.push({ type: "text", text: answer.slice(consumed, match.index) });
    }
    segments.push({ type: "marker", n, raw: match[0] });
    consumed = match.index + match[0].length;
  }
  if (consumed < answer.length) {
    segments.push({ type: "text", text: answer.slice(consumed) });
  }
  return segments;
}
