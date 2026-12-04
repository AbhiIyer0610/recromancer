import { describe, expect, it } from "vitest";
import { contrastRatio, hexToRgb, relativeLuminance } from "./contrast";
import tokensCss from "./tokens.css?raw";

const DECLARATION = /(--[a-z0-9-]+)\s*:\s*([^;]+);/g;
const HEX6 = /^#[0-9a-fA-F]{6}$/;

/** Every `--name: value;` in the file. Fails the test for any value that is not six-digit hex. */
function parseTokens(css: string): Record<string, string> {
  const tokens: Record<string, string> = {};
  for (const match of css.matchAll(DECLARATION)) {
    const name = match[1] ?? "";
    const value = (match[2] ?? "").trim();
    if (!HEX6.test(value)) {
      throw new Error(`Token ${name} is not a six-digit hex colour: ${value}`);
    }
    if (name in tokens) {
      throw new Error(`Token ${name} is declared twice`);
    }
    tokens[name] = value;
  }
  return tokens;
}

const TEXT_MIN = 4.5;
const BORDER_MIN = 3;

/** [foreground, backgrounds, minimum]. Every text, border and focus pair of the haunted shell. */
const GROUPS: [string, string[], number][] = [
  // Body text over the page, sky and nav
  ["--ink", ["--night-0", "--night-1", "--night-2", "--sky-glow"], TEXT_MIN],
  ["--muted", ["--night-0", "--night-1", "--night-2", "--sky-glow"], TEXT_MIN],
  ["--slime", ["--night-0", "--night-1", "--night-2", "--sky-glow"], TEXT_MIN],
  ["--candle", ["--night-0", "--night-1", "--night-2", "--sky-glow"], TEXT_MIN],
  // Cards, citations, steps
  ["--ink", ["--card-top", "--card-bottom", "--cite-bg", "--field-bg"], TEXT_MIN],
  ["--muted", ["--card-top", "--card-bottom", "--cite-bg", "--field-bg"], TEXT_MIN],
  ["--slime", ["--card-top", "--card-bottom", "--cite-bg"], TEXT_MIN],
  ["--pumpkin", ["--night-0", "--night-1", "--card-top", "--card-bottom"], TEXT_MIN],
  ["--candle", ["--cite-bg", "--card-top", "--card-bottom"], TEXT_MIN],
  ["--danger", ["--card-top", "--card-bottom"], TEXT_MIN],
  // Tombstones
  ["--ink", ["--stone-top", "--stone-bottom"], TEXT_MIN],
  ["--candle", ["--stone-top"], TEXT_MIN],
  // Small coloured parts
  ["--peach", ["--night-2", "--mark-bg"], TEXT_MIN],
  ["--lilac", ["--badge-bg"], TEXT_MIN],
  ["--ink-dark", ["--primary-top", "--pumpkin-deep", "--pumpkin"], TEXT_MIN],
  ["--white", ["--seal"], TEXT_MIN],
  // Borders and the focus ring (slime), non-text
  ["--edge", ["--night-0", "--night-2", "--card-top", "--card-bottom"], BORDER_MIN],
  ["--violet", ["--night-0", "--field-bg"], BORDER_MIN],
  ["--stone-edge", ["--night-0", "--stone-top"], BORDER_MIN],
  ["--pumpkin", ["--night-0", "--card-top"], BORDER_MIN],
  ["--pumpkin-deep", ["--night-0"], BORDER_MIN],
  ["--blood", ["--night-0", "--card-bottom"], BORDER_MIN],
  ["--stone", ["--night-0"], BORDER_MIN],
  [
    "--slime",
    [
      "--night-0",
      "--night-1",
      "--night-2",
      "--sky-glow",
      "--card-top",
      "--card-bottom",
      "--field-bg",
      "--cite-bg",
      "--stone-top",
      "--stone-bottom",
    ],
    BORDER_MIN,
  ],
];

const PAIRS: [string, string, number][] = GROUPS.flatMap(([foreground, backgrounds, minimum]) =>
  backgrounds.map((background): [string, string, number] => [foreground, background, minimum]),
);

const REQUIRED_TOKENS = [...new Set(PAIRS.flatMap(([foreground, background]) => [foreground, background]))];

// The tokens merged from the kit's :root block (design.md, Open Question 33).
const KIT_TOKENS = [
  "--night-0",
  "--night-1",
  "--night-2",
  "--ink",
  "--muted",
  "--pumpkin",
  "--pumpkin-deep",
  "--candle",
  "--slime",
  "--violet",
  "--blood",
  "--stone",
];

describe("contrast maths", () => {
  it("gives 21 for black on white and 1 for equal colours", () => {
    expect(contrastRatio("#000000", "#ffffff")).toBeCloseTo(21, 5);
    expect(contrastRatio("#7a7094", "#7a7094")).toBeCloseTo(1, 5);
  });

  it("is symmetric", () => {
    expect(contrastRatio("#0d0b14", "#8ef0c0")).toBeCloseTo(contrastRatio("#8ef0c0", "#0d0b14"), 10);
  });

  it("matches a known mid-grey value", () => {
    // #767676 on white is the classic 4.54:1 case.
    expect(contrastRatio("#767676", "#ffffff")).toBeGreaterThan(4.5);
    expect(contrastRatio("#777777", "#ffffff")).toBeLessThan(4.5);
  });

  it("parses hex and rejects other forms", () => {
    expect(hexToRgb("#0d0b14")).toEqual({ r: 13, g: 11, b: 20 });
    expect(hexToRgb("#FFFFFF")).toEqual({ r: 255, g: 255, b: 255 });
    for (const bad of ["fff", "#fff", "#12345", "#1234567", "#gggggg", "rgb(0,0,0)", "red", ""]) {
      expect(() => hexToRgb(bad)).toThrow();
    }
  });

  it("has luminance 0 for black and 1 for white", () => {
    expect(relativeLuminance("#000000")).toBe(0);
    expect(relativeLuminance("#ffffff")).toBeCloseTo(1, 10);
  });
});

describe("tokens.css", () => {
  const tokens = parseTokens(tokensCss);

  it("parses as six-digit hex only, with no token declared twice", () => {
    expect(Object.keys(tokens).length).toBeGreaterThanOrEqual(30);
  });

  it("contains every variable of the kit's old :root block, with the colours of the kit except --violet", () => {
    for (const name of KIT_TOKENS) {
      expect(tokens[name], `${name} is missing`).toBeDefined();
    }
    expect(tokens["--night-0"]).toBe("#0d0818");
    expect(tokens["--ink"]).toBe("#f1ecff");
    expect(tokens["--pumpkin"]).toBe("#ff8a1f");
    expect(tokens["--slime"]).toBe("#8ff0c4");
    // --violet is raised from #6a4cc2 so the input border reaches 3:1 (design.md, Open Question 35).
    expect(tokens["--violet"]).not.toBe("#6a4cc2");
  });

  it("defines every token the pairs need", () => {
    for (const name of REQUIRED_TOKENS) {
      expect(tokens[name], `${name} is missing`).toBeDefined();
    }
  });

  it("checks a pair for every foreground and background", () => {
    expect(PAIRS.length).toBeGreaterThanOrEqual(70);
  });

  it.each(PAIRS)("%s on %s is at least %s:1", (foreground, background, minimum) => {
    const ratio = contrastRatio(tokens[foreground] ?? "", tokens[background] ?? "");
    expect(ratio, `${foreground} on ${background} is ${ratio.toFixed(2)}`).toBeGreaterThanOrEqual(minimum);
  });

  it("fails loudly for a value that is not six-digit hex, or a duplicate", () => {
    expect(() => parseTokens(":root { --a: rgb(0, 0, 0); }")).toThrow();
    expect(() => parseTokens(":root { --a: #fff; }")).toThrow();
    expect(() => parseTokens(":root { --a: #000000; --a: #111111; }")).toThrow();
  });
});
