import { describe, expect, it } from "vitest";
import { collapse, splitAtQuote } from "./highlight";

/** The oracle from design.md. Returns the split so a case can add its own expectations. */
function check(body: string, quote: string) {
  const split = splitAtQuote(body, quote);
  if (split !== null) {
    expect(split.before + split.match + split.after).toBe(body);
    expect(collapse(split.match)).toBe(collapse(quote.trim()));
    expect(split.match).toBe(split.match.trim());
  }
  return split;
}

describe("collapse", () => {
  it("turns every whitespace run into one space", () => {
    expect(collapse("a  b\t\tc\r\nd\n\ne")).toBe("a b c d e");
    expect(collapse("  x  ")).toBe(" x ");
    expect(collapse("")).toBe("");
  });
});

describe("splitAtQuote: exact cases", () => {
  it("finds a quote in the middle", () => {
    expect(check("one two three", "two")).toEqual({ before: "one ", match: "two", after: " three" });
  });

  it("finds a quote at the start", () => {
    expect(check("one two", "one")).toEqual({ before: "", match: "one", after: " two" });
  });

  it("finds a quote at the end", () => {
    expect(check("one two", "two")).toEqual({ before: "one ", match: "two", after: "" });
  });

  it("finds a quote equal to the whole body", () => {
    expect(check("whole body", "whole body")).toEqual({ before: "", match: "whole body", after: "" });
  });

  it("uses the first of repeated occurrences", () => {
    expect(check("aa bb aa bb", "aa")).toEqual({ before: "", match: "aa", after: " bb aa bb" });
  });

  it("uses the first occurrence when matches overlap", () => {
    expect(check("ababab", "abab")).toEqual({ before: "", match: "abab", after: "ab" });
  });

  it("is case sensitive", () => {
    expect(check("Hello World", "hello world")).toBeNull();
  });

  it("returns null for an absent quote", () => {
    expect(check("one two three", "four")).toBeNull();
  });

  it("returns null for a quote longer than the body", () => {
    expect(check("short", "short and then some")).toBeNull();
  });

  it("returns null for an empty quote", () => {
    expect(check("body", "")).toBeNull();
  });

  it.each(["   ", "\n", "\t \r\n", "\u00a0"])("returns null for the all-whitespace quote %j", (quote) => {
    expect(check("body with   spaces\nand lines", quote)).toBeNull();
  });

  it("treats regular expression characters literally", () => {
    expect(check("call f(x).*[0] now", "f(x).*[0]")).toEqual({
      before: "call ",
      match: "f(x).*[0]",
      after: " now",
    });
    expect(check("abc", ".*")).toBeNull();
  });

  it("handles non-ASCII text", () => {
    expect(check("caf\u00e9 \u2603 snow", "\u2603 snow")).toEqual({
      before: "caf\u00e9 ",
      match: "\u2603 snow",
      after: "",
    });
    expect(check("emoji \ud83d\udc7b here", "\ud83d\udc7b here")).toEqual({
      before: "emoji ",
      match: "\ud83d\udc7b here",
      after: "",
    });
  });

  it("returns null for an empty body", () => {
    expect(check("", "x")).toBeNull();
  });
});

describe("splitAtQuote: whitespace tolerance", () => {
  it("matches a quote that spans a newline in the body", () => {
    const body = "Cache invalidation raced\nwith the nightly import.";
    const split = check(body, "raced with the nightly");
    expect(split).toEqual({
      before: "Cache invalidation ",
      match: "raced\nwith the nightly",
      after: " import.",
    });
  });

  it("matches a quote that spans a CRLF line break", () => {
    const split = check("alpha beta\r\ngamma delta", "beta gamma");
    expect(split?.match).toBe("beta\r\ngamma");
  });

  it("matches single spaces in the quote against double spaces and tabs in the body", () => {
    expect(check("a  b\t\tc   d", "a b c d")).toEqual({ before: "", match: "a  b\t\tc   d", after: "" });
    expect(check("x a  b\tc y", "a b c")?.match).toBe("a  b\tc");
  });

  it("matches a quote with a newline against a single space in the body", () => {
    expect(check("one two three", "one\ntwo")?.match).toBe("one two");
  });

  it("ignores leading and trailing whitespace in the quote", () => {
    const trimmed = check("one two three", "two");
    expect(check("one two three", "  two \n")).toEqual(trimmed);
    expect(check("one two three", "\ttwo")).toEqual(trimmed);
  });

  it("does not include surrounding body whitespace in the match", () => {
    const split = check("  lead  mid  tail  ", "mid");
    expect(split).toEqual({ before: "  lead  ", match: "mid", after: "  tail  " });
  });

  it("handles a body with leading whitespace", () => {
    expect(check("\n\n  start here", "start here")).toEqual({
      before: "\n\n  ",
      match: "start here",
      after: "",
    });
  });

  it("treats a non-breaking space as whitespace", () => {
    expect(check("a\u00a0\u00a0b", "a b")?.match).toBe("a\u00a0\u00a0b");
  });

  it("does not match across a missing space", () => {
    expect(check("ab", "a b")).toBeNull();
    expect(check("a b", "ab")).toBeNull();
  });

  it("returns null when only part of the quote is present across a line break", () => {
    expect(check("alpha\nbeta", "alpha gamma")).toBeNull();
  });
});
