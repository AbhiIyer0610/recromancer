export interface QuoteSplit {
  before: string;
  match: string;
  after: string;
}

const WHITESPACE = /\s/;

/** Replace every run of whitespace (JS \s) with a single space. */
export function collapse(text: string): string {
  return text.replace(/\s+/g, " ");
}

/**
 * Find the first occurrence of `quote` in `body`, ignoring differences in whitespace, and return
 * the pieces of the ORIGINAL body around it. The match is the original span, so it may contain
 * line breaks, tabs or repeated spaces that the quote does not.
 *
 * Returns null when the quote is empty or all whitespace, or is not found.
 * When non-null: before + match + after === body, and
 * collapse(match) === collapse(quote.trim()).
 */
export function splitAtQuote(body: string, quote: string): QuoteSplit | null {
  const needle = collapse(quote.trim());
  if (needle === "") {
    return null;
  }

  // Collapsed body, plus the original offset of each of its characters.
  const characters: string[] = [];
  const offsets: number[] = [];
  let i = 0;
  while (i < body.length) {
    const character = body.charAt(i);
    if (WHITESPACE.test(character)) {
      characters.push(" ");
      offsets.push(i);
      i += 1;
      while (i < body.length && WHITESPACE.test(body.charAt(i))) {
        i += 1;
      }
    } else {
      characters.push(character);
      offsets.push(i);
      i += 1;
    }
  }

  const at = characters.join("").indexOf(needle);
  if (at < 0) {
    return null;
  }
  const start = offsets[at];
  const last = offsets[at + needle.length - 1];
  if (start === undefined || last === undefined) {
    return null;
  }
  // The needle is trimmed, so its first and last characters are not whitespace. Each maps to
  // exactly one original character.
  const end = last + 1;
  return { before: body.slice(0, start), match: body.slice(start, end), after: body.slice(end) };
}
