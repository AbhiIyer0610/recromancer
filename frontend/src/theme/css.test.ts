import { describe, expect, it } from "vitest";
import kitRaw from "./halloween.css?raw";
import stylesRaw from "./styles.css?raw";
import tokensRaw from "./tokens.css?raw";

// Static checks of the two stylesheets (Requirements 8.1, 8.17, 8.18, 8.19).

function stripComments(css: string): string {
  return css.replace(/\/\*[\s\S]*?\*\//g, "");
}

const kit = stripComments(kitRaw);
const styles = stripComments(stylesRaw);
const tokens = stripComments(tokensRaw);
const compactKit = kit.replace(/\s+/g, "");
const compactStyles = styles.replace(/\s+/g, "");
/** The two stylesheets together, as the browser sees the rules (styles.css loads last). */
const compactAll = compactKit + compactStyles;

function keyframes(css: string): Record<string, string> {
  const found: Record<string, string> = {};
  for (const match of css.matchAll(/@keyframes\s+([A-Za-z0-9_-]+)\s*\{/g)) {
    let depth = 1;
    let index = match.index + match[0].length;
    const start = index;
    while (index < css.length && depth > 0) {
      const character = css[index];
      if (character === "{") {
        depth += 1;
      } else if (character === "}") {
        depth -= 1;
      }
      index += 1;
    }
    found[match[1] ?? ""] = css.slice(start, index - 1);
  }
  return found;
}

function splitTopLevel(value: string): string[] {
  const parts: string[] = [];
  let depth = 0;
  let current = "";
  for (const character of value) {
    if (character === "(") {
      depth += 1;
    } else if (character === ")") {
      depth -= 1;
    }
    if (character === "," && depth === 0) {
      parts.push(current);
      current = "";
    } else {
      current += character;
    }
  }
  parts.push(current);
  return parts;
}

interface Cycle {
  text: string;
  seconds: number;
}

/** The full cycle of each animation: its duration, doubled when it alternates. */
function cycles(css: string): Cycle[] {
  const out: Cycle[] = [];
  for (const match of css.matchAll(/(?<![-\w])animation(-duration)?\s*:\s*([^;}]+)/g)) {
    for (const item of splitTopLevel(match[2] ?? "")) {
      const time = /(?:^|\s)(\d*\.?\d+)(ms|s)(?![a-z])/.exec(item);
      if (time === null) {
        continue;
      }
      const base = Number(time[1]) * (time[2] === "ms" ? 0.001 : 1);
      const alternates = match[1] === undefined && /\balternate(-reverse)?\b/.test(item);
      out.push({ text: item.trim(), seconds: alternates ? base * 2 : base });
    }
  }
  return out;
}

describe("keyframes", () => {
  const all = { ...keyframes(kit), ...keyframes(styles) };

  it("finds the keyframes of both files", () => {
    for (const name of ["creak", "planchette", "rise", "flapL", "sail", "sail-back", "settle", "line-in"]) {
      expect(all[name], `${name} not found`).toBeDefined();
    }
    expect(Object.keys(all).length).toBeGreaterThan(20);
  });

  it("animate only transform and opacity (Requirement 8.18)", () => {
    for (const [name, body] of Object.entries(all)) {
      const properties = new Set(Array.from(body.matchAll(/([a-z-]+)\s*:/g), (match) => match[1] ?? ""));
      expect(properties.size, `${name} has no property`).toBeGreaterThan(0);
      for (const property of properties) {
        expect(["transform", "opacity"], `${name} animates ${property}`).toContain(property);
      }
    }
  });

  it("never turns the board more than 8 degrees either way", () => {
    const angles = Array.from((all.creak ?? "").matchAll(/rotate\((-?[\d.]+)deg\)/g), (match) => Math.abs(Number(match[1])));
    expect(angles.length).toBeGreaterThan(3);
    expect(Math.max(...angles)).toBeLessThanOrEqual(8);
  });
});

describe("flash rate (Requirement 8.18)", () => {
  const all = [...cycles(kit), ...cycles(styles)];

  it("reads a sensible number of animations", () => {
    expect(all.length).toBeGreaterThan(20);
    expect(all.some((cycle) => /flap/.test(cycle.text))).toBe(true);
  });

  it("has no animation whose cycle is shorter than a third of a second (3 per second)", () => {
    for (const cycle of all) {
      expect(cycle.seconds, cycle.text).toBeGreaterThanOrEqual(1 / 3);
    }
  });

  it("measures the fastest one, the bat wing, at 0.56 s per cycle", () => {
    const fastest = Math.min(...all.map((cycle) => cycle.seconds));
    expect(fastest).toBeCloseTo(0.56, 5);
  });
});

describe("reduced motion", () => {
  it("removes every animation and transition in the kit's media block", () => {
    expect(compactKit).toContain(
      "@media(prefers-reduced-motion:reduce){*,*::before,*::after{animation:none!important;transition:none!important}",
    );
  });

  it("shows the Risers still, not hidden, when motion is reduced", () => {
    expect(compactKit).toContain(".riser{transform:none}");
  });

  it("does not hide anything behind an entrance animation's base style", () => {
    // Entrance animations use fill-mode backwards or both, so the base style is the visible one.
    expect(compactStyles).toContain(".settle{animation:settle1sease-outboth;}");
    expect(compactStyles).toContain("animation:line-in0.6sease-outbackwards;");
  });
});

describe("layers and layout (Requirements 8.1 and 8.17)", () => {
  it("makes the sky, stars, fog, spotlight, scenery and floaters fixed", () => {
    for (const selector of [".sky", ".stars", ".fog", ".spotlight", ".scenery", ".floaters"]) {
      expect(compactKit, selector).toMatch(new RegExp(`\\${selector}\\{[^}]*position:fixed`));
    }
  });

  it("stops every decorative layer from taking the pointer", () => {
    for (const selector of [".sky", ".stars", ".fog", ".spotlight", ".scenery", ".floaters", ".riser"]) {
      expect(compactAll, selector).toMatch(new RegExp(`\\${selector}\\{[^}]*pointer-events:none`));
    }
  });

  it("keeps the content column at most 1080 px wide, centred, above the scenery", () => {
    expect(compactStyles).toMatch(/\.shell\{[^}]*max-width:1080px/);
    expect(compactStyles).toMatch(/\.shell\{[^}]*margin:0auto/);
    expect(compactStyles).toMatch(/\.shell\{[^}]*z-index:3/);
    expect(compactKit).toMatch(/\.scenery\{[^}]*z-index:1/);
  });

  it("shows the side scenery at 1100 px and wider, and hides it below", () => {
    expect(compactKit).toContain("@media(max-width:1099.98px){.rail{display:none}");
    expect(compactKit).not.toMatch(/@media\(max-width:1100px\)\{\.rail/);
  });
});

describe("colours (Requirement 8.19)", () => {
  it("styles.css has no colour literal: every colour is a token or a mix of tokens", () => {
    expect(styles).not.toMatch(/#[0-9a-fA-F]{3,8}\b/);
    expect(styles).not.toMatch(/\b(rgb|rgba|hsl|hsla|hwb|lab|lch|oklab|oklch)\(/i);
  });

  it("only uses variables that are defined", () => {
    // --i is set inline on each answer line; --mx and --my are written by the spotlight hook.
    const runtime = new Set(["--i", "--mx", "--my"]);
    const defined = new Set([
      ...Array.from(tokens.matchAll(/(--[a-z0-9-]+)\s*:/g), (match) => match[1] ?? ""),
      ...Array.from(styles.matchAll(/(--[a-z0-9-]+)\s*:/g), (match) => match[1] ?? ""),
      ...runtime,
    ]);
    const used = Array.from(styles.matchAll(/var\((--[a-z0-9-]+)/g), (match) => match[1] ?? "");
    expect(used.length).toBeGreaterThan(80);
    for (const name of used) {
      expect(defined.has(name), `${name} is used but not defined`).toBe(true);
    }
  });

  it("no longer carries a :root block in the kit (merged into tokens.css)", () => {
    expect(kit).not.toMatch(/:root\s*\{/);
  });
});

describe("fonts", () => {
  it("keeps body text in system fonts", () => {
    expect(styles).toMatch(/--font-body:\s*system-ui/);
    expect(compactStyles).toMatch(/body\{[^}]*font-family:var\(--font-body\)/);
  });

  it("gives the display font a fallback stack", () => {
    const match = /--display:\s*([^;]+);/.exec(styles);
    expect(match?.[1]).toContain('"Creepster"');
    expect(match?.[1]).toContain("Georgia");
    expect(match?.[1]).toMatch(/serif\s*$/);
  });
});

describe("focus", () => {
  it("has a :focus-visible rule and never removes the outline", () => {
    expect(compactStyles).toMatch(/:focus-visible,\[tabindex="-1"\]:focus\{outline:3pxsolidvar\(--slime\)/);
    expect(styles).not.toMatch(/outline\s*:\s*(none|0)\b/);
    expect(kit).not.toMatch(/outline\s*:\s*(none|0)\b/);
  });
});

describe("nothing remote", () => {
  it("has no url(), @import, @font-face or host in either stylesheet", () => {
    for (const css of [kit, styles, tokens]) {
      expect(css).not.toMatch(/url\(|@import|@font-face|https?:\/\//);
    }
  });
});
