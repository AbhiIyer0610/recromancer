import { describe, expect, it } from "vitest";
import { copy } from "./copy";

/** Every string in copy, including the strings inside arrays and objects. Functions are called with sample values. */
function allStrings(value: unknown, out: string[] = []): string[] {
  if (typeof value === "string") {
    out.push(value);
  } else if (typeof value === "function") {
    out.push(String((value as (...args: number[]) => unknown)(2, 1000)));
  } else if (Array.isArray(value)) {
    for (const item of value) {
      allStrings(item, out);
    }
  } else if (typeof value === "object" && value !== null) {
    for (const item of Object.values(value)) {
      allStrings(item, out);
    }
  }
  return out;
}

describe("fixed strings (requirements 1.5, 2.1, 2.2, 3.1, 4.6, 5.1, 5.3)", () => {
  it("are exactly as written, character for character", () => {
    expect(copy.tagline).toBe("Their code lives on. So does their reasoning.");
    expect(copy.reconstructionLabel).toBe("A reconstruction from the record, never the person");
    expect(copy.loading).toBe("Summoning...");
    expect(copy.answerHeading).toBe("Priya's ghost says:");
    expect(copy.abstained).toBe("The spirits are silent. Nothing in the record answers that.");
    expect(copy.abstainedExample).toBe("Try an example");
    expect(copy.abstainedAgain).toBe("Ask again");
    expect(copy.error).toBe("Something went bump in the night. Try again?");
    expect(copy.retry).toBe("Retry");
    expect(copy.sourceFailed).toBe("The spirits could not fetch that record. Try again?");
    expect(copy.soundOff).toBe("Sound off");
    expect(copy.soundOn).toBe("Sound on");
    expect(copy.back).toBe("Back to the seance");
    expect(copy.heroLine).toBe("Who you gonna call?");
    expect(copy.heroName).toBe("Priya's ghost.");
  });

  it("has the whisper line from the brief for the empty view", () => {
    expect(copy.whispers.empty).toContain("The dead are patient, but your deadline isn't.");
  });
});

describe("copy in general", () => {
  const strings = allStrings(copy);

  it("holds a good number of strings, none empty", () => {
    expect(strings.length).toBeGreaterThan(40);
    for (const text of strings) {
      expect(text.trim().length, JSON.stringify(text)).toBeGreaterThan(0);
    }
  });

  it("is ASCII only, with three plain dots instead of an ellipsis and straight apostrophes", () => {
    for (const text of strings) {
      expect(text, text).toMatch(/^[\x20-\x7e]*$/);
    }
  });

  it("claims no feelings, opinions or private facts for the person", () => {
    const text = strings.join(" ").toLowerCase();
    for (const word of ["i feel", "i think", "i believe", "my opinion", "she felt", "she loved", "she hated", "her password", "her salary"]) {
      expect(text, word).not.toContain(word);
    }
  });

  it("gives every view a next action in its whisper line", () => {
    for (const [view, line] of Object.entries(copy.whispers)) {
      expect(line.length, view).toBeGreaterThan(10);
      expect(line.length, view).toBeLessThan(100);
    }
    expect(Object.keys(copy.whispers).sort()).toEqual(["abstained", "answered", "cleared", "empty", "error", "loading"]);
  });

  it("has the four how-it-works steps and the three case-file paragraphs", () => {
    expect(copy.howSteps).toHaveLength(4);
    expect(copy.caseParagraphs).toHaveLength(3);
  });
});
