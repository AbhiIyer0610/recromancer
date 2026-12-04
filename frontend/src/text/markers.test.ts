import { describe, expect, it } from "vitest";
import { type Segment, splitMarkers } from "./markers";

function join(segments: Segment[]): string {
  return segments.map((segment) => (segment.type === "text" ? segment.text : segment.raw)).join("");
}

function kinds(segments: Segment[]): string[] {
  return segments.map((segment) => (segment.type === "text" ? "t" : `m${segment.n}`));
}

const text = (value: string): Segment => ({ type: "text", text: value });
const marker = (n: number, raw = `[${n}]`): Segment => ({ type: "marker", n, raw });

describe("splitMarkers", () => {
  it.each<[string, string, number, Segment[]]>([
    ["an empty answer", "", 3, []],
    ["no markers", "plain text", 3, [text("plain text")]],
    ["a marker at the start", "[1] first", 3, [marker(1), text(" first")]],
    ["a marker at the end", "last [2]", 3, [text("last "), marker(2)]],
    ["only a marker", "[3]", 3, [marker(3)]],
    ["adjacent markers", "[1][2]", 3, [marker(1), marker(2)]],
    ["a repeated marker", "[1] and [1]", 3, [marker(1), text(" and "), marker(1)]],
    ["n equal to the count", "x [3]", 3, [text("x "), marker(3)]],
    ["n one above the count", "x [4]", 3, [text("x [4]")]],
    ["count zero", "x [1]", 0, [text("x [1]")]],
    ["zero", "x [0]", 3, [text("x [0]")]],
    ["a leading zero", "x [01]", 3, [text("x [01]")]],
    ["a four digit number", "x [1000]", 5000, [text("x [1000]")]],
    ["a huge digit string", "x [99999999999999999999]", 3, [text("x [99999999999999999999]")]],
    ["an unclosed bracket", "x [1", 3, [text("x [1")]],
    ["a doubled closing bracket", "[1]]", 3, [marker(1), text("]")]],
    ["a doubled opening bracket", "[[1]]", 3, [text("["), marker(1), text("]")]],
    ["spaces inside", "x [ 1 ]", 3, [text("x [ 1 ]")]],
    ["a decimal", "x [1.5]", 3, [text("x [1.5]")]],
    ["a negative number", "x [-1]", 3, [text("x [-1]")]],
    ["a valid marker after an invalid one", "[4] then [2]", 3, [text("[4] then "), marker(2)]],
    ["non-ASCII text around markers", "caf\u00e9 [1] \u2603", 1, [text("caf\u00e9 "), marker(1), text(" \u2603")]],
    ["a markdown link look-alike", "[1](http)", 1, [marker(1), text("(http)")]],
  ])("%s", (_name, answer, count, expected) => {
    const segments = splitMarkers(answer, count);
    expect(segments).toEqual(expected);
    expect(join(segments)).toBe(answer);
  });

  it("round-trips a mix of valid and invalid markers", () => {
    const answer = "a [1] b [0] c [2] d [03] e [7] f [3]]";
    const segments = splitMarkers(answer, 3);
    expect(join(segments)).toBe(answer);
    expect(kinds(segments)).toEqual(["t", "m1", "t", "m2", "t", "m3", "t"]);
  });

  it("never yields two text segments in a row", () => {
    const segments = splitMarkers("[9] [8] [1] [7]", 1);
    for (let i = 1; i < segments.length; i += 1) {
      expect(segments[i]?.type === "text" && segments[i - 1]?.type === "text").toBe(false);
    }
  });
});
