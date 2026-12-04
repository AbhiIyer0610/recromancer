// Splits an answer into "lines" (sentences) so they can fade in one after another. No imports.

/** A sentence end: . ! or ? and any citation markers right after it, followed by whitespace or the end. */
const SENTENCE_END = /[.!?](?:\s*\[\d+\])*(?=\s|$)/g;

/**
 * Cut the text after each sentence end, keeping the whitespace that follows with the sentence
 * before it. Every character is kept, in order: lines.join("") is exactly the input. A text with no
 * sentence end is one line; an empty text has no lines.
 */
export function splitLines(text: string): string[] {
  const lines: string[] = [];
  let start = 0;
  for (const match of text.matchAll(SENTENCE_END)) {
    let end = match.index + match[0].length;
    while (end < text.length && /\s/.test(text.charAt(end))) {
      end += 1;
    }
    if (end > start) {
      lines.push(text.slice(start, end));
      start = end;
    }
  }
  if (start < text.length) {
    lines.push(text.slice(start));
  }
  return lines;
}
