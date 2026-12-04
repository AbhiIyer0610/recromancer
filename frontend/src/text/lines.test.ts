import { describe, expect, it } from "vitest";
import { splitLines } from "./lines";

/** The oracle: no character is added, removed or reordered. */
function check(text: string): string[] {
  const lines = splitLines(text);
  expect(lines.join("")).toBe(text);
  for (const line of lines) {
    expect(line.length).toBeGreaterThan(0);
  }
  return lines;
}

describe("splitLines", () => {
  it("splits after each sentence end and keeps the whitespace with the sentence before", () => {
    expect(check("One. Two! Three? Four")).toEqual(["One. ", "Two! ", "Three? ", "Four"]);
  });

  it("keeps citation markers with the sentence they follow", () => {
    expect(check("First claim [1]. Second claim. [2] Third [3].")).toEqual([
      "First claim [1]. ",
      "Second claim. [2] ",
      "Third [3].",
    ]);
    expect(check("Done.[1] Next.")).toEqual(["Done.[1] ", "Next."]);
    expect(check("Done. [1][2] Next.")).toEqual(["Done. [1][2] ", "Next."]);
  });

  it("returns no lines for an empty text and one line for a text with no sentence end", () => {
    expect(check("")).toEqual([]);
    expect(check("no full stop")).toEqual(["no full stop"]);
    expect(check("  ")).toEqual(["  "]);
  });

  it("does not split inside numbers, versions or after a full stop with no space", () => {
    expect(check("Pi is 3.14 and v2.0.1 shipped")).toEqual(["Pi is 3.14 and v2.0.1 shipped"]);
    expect(check("a.b c.d")).toEqual(["a.b c.d"]);
  });

  it("keeps newlines, tabs and runs of spaces", () => {
    const lines = check("One.\n\nTwo.\t Three.   ");
    expect(lines).toEqual(["One.\n\n", "Two.\t ", "Three.   "]);
  });

  it("handles a sentence end at the very start and at the very end", () => {
    expect(check(". a")).toEqual([". ", "a"]);
    expect(check("a.")).toEqual(["a."]);
    expect(check("...")).toEqual(["..."]);
  });

  it("round-trips non-ASCII text and brackets that are not markers", () => {
    check("Caf\u00e9 \u2603 done. [x] not a marker. [1.5] neither.");
    check("Quote: \"hi.\" Next.");
    check("[1] first [2] second");
  });

  it("round-trips many generated texts", () => {
    let seed = 42;
    const next = (): number => {
      seed = (seed * 16807) % 2147483647;
      return (seed - 1) / 2147483646;
    };
    const pieces = ["a", "bb", ".", "!", "?", " ", "  ", "\n", "\t", "[1]", "[22]", "[", "]", "3.5", "x. y"];
    for (let trial = 0; trial < 500; trial += 1) {
      let text = "";
      const length = Math.floor(next() * 14);
      for (let i = 0; i < length; i += 1) {
        text += pieces[Math.floor(next() * pieces.length)] ?? "";
      }
      check(text);
    }
  });
});
